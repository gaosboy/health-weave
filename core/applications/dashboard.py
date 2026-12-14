"""Project caller-bound public pages into a single offline daily journal."""
from dataclasses import asdict
from datetime import datetime, timedelta
from importlib.resources import files
import json
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..infrastructure.files import atomic_write, private_directory, writer_lock
from ..language.models import HealthError, safe_id


def vocabulary(words):
    return dict(pair.split('=', 1) for pair in words.split())


LABELS = vocabulary("""
observation=健康观测 health_profile=健康档案 category_event=分类事件 category_interval=分类区间
sleep_episode=睡眠时段 sleep_stage_interval=睡眠阶段 sleep_assessment=睡眠评估 workout_session=运动
daily_activity=每日活动 physiological_cycle=生理周期 recovery_assessment=恢复评估 wellbeing_assessment=身心评估
mindfulness_session=正念练习 annotation=标签与笔记 rest_period=休息期 sleep_recommendation=睡眠建议
signal_series=连续信号 measurement_group=测量组 entity_relation=记录关联 device_snapshot=设备信息 device_observation=设备观测
heart_rate_estimate=行为心率估计 behavior=行为 resting=静息 walking=步行 lookback_days=回看天数
bpm=心率 minimum_bpm=最低心率 maximum_bpm=最高心率 mean_bpm=平均心率 median_bpm=心率中位数
representative_bpm=代表心率 window_open=窗口未关闭 interval_value=区间单值 window_summary=窗口统计
heart_rate=心率 resting_heart_rate=静息心率 hrv=心率变异性 respiratory_rate=呼吸频率 oxygen_saturation=血氧饱和度
temperature_deviation=体温偏差 temperature_trend_deviation=体温趋势偏差 skin_temperature=皮肤温度 body_temperature=体温
body_mass=体重 height=身高 step_count=步数 active_energy=活动消耗 basal_energy=基础消耗 total_energy=总消耗
distance=距离 equivalent_walking_distance=等效步行距离 vo2_max=最大摄氧量 cardiovascular_age=心血管年龄
pulse_wave_velocity=脉搏波速度 breathing_disturbance_index=呼吸紊乱指数 motion_count=动作次数
metabolic_equivalent=代谢当量 met_minutes=代谢当量分钟
reported_age=年龄 biological_sex=生理性别 height_m=身高 weight_kg=体重 birth_date=出生日期 effective_date=生效日期
domain=领域 value=数值 source_value=原分类 method=方法 stage=阶段 source_stage=原阶段 offset_seconds=偏移
duration_seconds=时长 kind=类型 time_in_bed=卧床 total_sleep_duration=总睡眠 awake_time=清醒
deep_sleep_duration=深睡 light_sleep_duration=浅睡 rem_sleep_duration=快速眼动睡眠 latency=入睡潜伏期
restless_periods=躁动次数 algorithm=算法 scores=评分 contributors=影响因素 efficiency=睡眠效率
sleep_score_delta=睡眠分变化 readiness_score_delta=准备度变化 activity=活动 energy_kcal=能量 distance_m=距离
intensity=强度 label=名称 recording_method=记录方式 steps=步数 active_energy_kcal=活动消耗 total_energy_kcal=总消耗
equivalent_walking_distance_m=等效步行距离 quantities=指标 day_boundary=日期边界 score=评分 calibration_state=校准状态
category=分类 mood=心情 codes=标签 text=内容 comment=备注 custom_name=自定义名称 end_date=结束日期
local_start_time=当地开始时间 local_end_time=当地结束时间 start_date=开始日期 episodes=休息记录 status=状态
recommendation=建议 timezone_offset_seconds=时区偏移 start_offset_seconds=开始偏移 end_offset_seconds=结束偏移
metric=指标 aggregation=统计口径 context=场景 interval_seconds=采样间隔 samples=样本 relation=关系 members=成员
manufacturer=厂商 hardware=硬件 firmware=固件 color=颜色 design=款式 size=尺寸 setup_at=设置时间
battery_level=电量 charging=正在充电 in_charger=位于充电座
present=已提供 not_reported=未报告 explicit_null=明确为空 not_authorized=未授权 not_supported=不支持
pending=待定 unscorable=无法评分 invalid=无效 not_applicable=不适用 conflict=冲突 provisional=暂定
point=单点 mean=均值 minimum=最小值 maximum=最大值 interval_sum=区间和 cumulative=累计
source_unknown=来源未注明 source_defined=来源定义 synthetic=合成 sleep=睡眠 rest=休息 walk=步行
deep=深睡 light=浅睡 rem=快速眼动 awake=清醒 breathing=呼吸 stress=压力 low=低 high=高
happy=开心 quiet=安静 early=偏早 contains=包含 night=夜间 goal=目标 readiness=准备度
""")
UNITS = vocabulary("""
bpm=bpm minimum_bpm=bpm maximum_bpm=bpm mean_bpm=bpm median_bpm=bpm representative_bpm=bpm lookback_days=天
reported_age=岁 height_m=m weight_kg=kg steps=步 restless_periods=次 efficiency=ratio battery_level=ratio
sleep_score_delta=分 readiness_score_delta=分 size=号 energy_kcal=kcal active_energy_kcal=kcal total_energy_kcal=kcal
distance_m=m equivalent_walking_distance_m=m time_in_bed=s awake_time=s latency=s
""")
RAW = {'text', 'comment', 'label', 'custom_name', 'source_value', 'source_stage', 'hardware',
       'manufacturer', 'firmware', 'color', 'design', 'recommendation'}
OMIT = {'device_id', 'device', 'parent', 'chunk_index', 'start', 'end', 'unit', 'samples',
        'target', 'subject', 'relations', 'members'}


def label(key):
    return LABELS.get(key, key)


def project(record, zone):
    """Keep reference identifiers and evidence out of the display model."""
    data = asdict(record.payload)
    start = record.start or data.get('start')
    end = record.end or data.get('end')

    def local(timestamp):
        return datetime.fromisoformat(timestamp).astimezone(zone).isoformat(sep=' ') if timestamp else ''

    day = record.reporting_date or local(start)[:10]
    source = record.provenance.get('source') or record.provenance.get('selected', {})
    if isinstance(source, dict):
        source = source.get('source')
    source = source or '未知来源'
    kind = label(record.entity_type)
    fields, metrics = [], []
    dimensions = [source]
    identity = [source]
    for key in ('method', 'aggregation', 'context', 'recording_method', 'activity', 'kind', 'behavior',
                'stage', 'algorithm', 'day_boundary', 'intensity', 'domain', 'metric', 'metric_id'):
        if data.get(key) is not None:
            identity.append((key, data[key]))
            if key not in ('metric', 'metric_id'):
                dimensions.append(f'{label(key)} {label(data[key])}')
    scope = ' · '.join(dimensions)
    metric = data.get('metric') or data.get('metric_id')

    def measure(name, value, unit, state=None, *, field=None):
        series = [identity, field, unit]
        if unit == 'ratio':
            value, unit = (round(value * 100, 10) if value is not None else None), '%'
        unit = {'degC': '°C', 'count': '步' if metric == 'step_count' else '次',
                'years': '岁', 'index': '指数', 'breaths/min': '次/分'}.get(unit, unit)
        shown = '缺失' if value is None else f'{value} {unit}'
        if state and state != 'present':
            shown += f'（{label(state)}）'
        fields.append([name, shown])
        if value is not None:
            metrics.append([name, unit, scope, value, series])

    if start or end:
        fields.append(['时间', ' 至 '.join(filter(None, (local(start), local(end))))])
    if record.reporting_date:
        fields.append(['报告日', record.reporting_date])
    if record.processing_state != 'complete':
        fields.append(['处理状态', label(record.processing_state)])
    states = record.field_states or {}
    for key, value in data.items():
        if key in OMIT or key in ('metric', 'metric_id'):
            continue
        if key in ('scores', 'score', 'contributors', 'quantities'):
            for item in ([value] if key == 'score' and value else value or []):
                name = f"{label(key)} · {label(item['name'])}"
                unit = item.get('unit')
                if 'system' in item:
                    name += f" · {item['system']}（{item['minimum']}–{item['maximum']}）"
                    unit = f"/{item['maximum']} 分"
                measure(name, item['value'], unit, item.get('state'),
                        field=[key, item['name'], item.get('system'), item.get('minimum'), item.get('maximum')])
        elif key == 'episodes':
            for episode in value:
                fields.append(['休息记录', local(episode['timestamp']) + ' ' + '、'.join(episode['tags'])])
        elif key == 'codes':
            if value:
                fields.append(['标签', '、'.join(value)])
        elif isinstance(value, bool):
            fields.append([label(key), '是' if value else '否'])
        elif isinstance(value, (int, float)):
            if key == 'value':
                measure(label(metric), value, data['unit'])
            else:
                unit = 's' if key.endswith(('_seconds', '_duration')) else UNITS[key]
                measure(label(key), value, unit, field=key)
        elif value is not None:
            fields.append([label(key), value if key in RAW else label(value)])
        elif key not in states:
            fields.append([label(key), '未报告'])
    for key, state in states.items():
        fields.append([label(key) + '状态', label(state)])
    for key, title in [('members', '成员数'), ('relations', '关联数')]:
        if data.get(key):
            fields.append([title, len(data[key])])
    for key in ('domain', 'value', 'category', 'stage', 'activity', 'kind', 'behavior', 'relation', 'status'):
        if isinstance(data.get(key), str):
            metrics.append([f'{label(key)} · {label(data[key])}', '条', scope, 1, [identity, key, data[key]]])

    def row(date):
        return dict(day=date, kind=kind, source=source, fields=fields, metrics=metrics)

    if start and end and record.entity_type in ('workout_session', 'mindfulness_session', 'category_interval',
                                                'physiological_cycle', 'rest_period', 'sleep_episode'):
        duration = datetime.fromisoformat(end) - datetime.fromisoformat(start)
        measure('起止间隔', duration.total_seconds(), 's')
    if not data.get('samples'):
        yield row(day)
        return
    base_fields, base_metrics = fields, metrics
    for sample in data['samples']:
        fields, metrics = base_fields.copy(), base_metrics.copy()
        stamp = sample['timestamp']
        offset = sample['offset_seconds']
        if not stamp and start:
            stamp = (datetime.fromisoformat(start) + timedelta(seconds=offset)).isoformat()
        fields.append(['采样', f'{local(stamp) or day or "无日期"}（偏移 {offset} s）'])
        if data['unit'] != 'category':
            measure(label(metric), sample['value'], data['unit'], sample['state'])
        elif sample['category'] is None:
            fields.append([label(metric), label(sample['state'])])
        if sample['category'] is not None:
            category = label(sample['category'])
            fields.append([label(metric), category])
            metrics.append([f'{label(metric)} · {category}', '条', scope, 1, [identity, sample['category']]])
        yield row(local(stamp)[:10] or day)


def export_dashboard(ops, paths, account, timezone):
    try:
        zone = ZoneInfo(timezone) if timezone is not None else None
    except (ValueError, ZoneInfoNotFoundError):
        raise HealthError('INVALID_TIMEZONE', 'Choose a valid IANA timezone') from None
    accounts = {item.account_id: item.display_name for item in ops.accounts.list()}
    owner = safe_id(ops.context.actor_account_id if account == 'self' else account)
    revisions = None
    rows = []

    def check(page):
        current = page.data_revision, page.coverage_revision
        if page.account_id != owner or (revisions is not None and revisions != current):
            raise HealthError('SNAPSHOT_EXPIRED', 'Dashboard snapshot changed. Retry export.', retryable=True)
        return current

    for operation, entity in ((ops.health, 'legacy_observation'), (ops.health, 'all'), (ops.devices, 'all')):
        cursor = None
        while True:
            try:
                page = operation.query(account_id=owner, entity=entity, cursor=cursor)
            except HealthError as error:
                if error.code == 'INVALID_CURSOR':
                    raise HealthError('SNAPSHOT_EXPIRED', 'Data changed. Retry export.', retryable=True) from None
                raise
            revisions = check(page)
            for record in page.records:
                if record.account_id != owner:
                    raise HealthError('OUTPUT_SCOPE', 'Unexpected record owner')
                rows.extend(project(record, zone))
            cursor = page.coverage.get('next_cursor')
            if not cursor:
                break

    latest = max((row['day'] for row in rows if row['day']), default=None)
    model = dict(owner=accounts[owner], timezone=timezone or '本机当地时间', rows=rows)
    payload = json.dumps(model, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
    # An editable install can map core.resources to a different worktree.
    root = Path(__file__).resolve().parents[2]
    assets = files('core.resources')
    if not (root / 'core' / 'resources').is_dir() and (root / 'pyproject.toml').is_file():
        assets = root / 'resources'
    template = assets.joinpath('dashboard-zh.html').read_text(encoding='utf8')
    content = template.replace('@@DATA@@', payload).encode()
    parent = paths.output.resolve() / owner
    target = parent / 'dashboard' / 'index.html'
    with writer_lock(paths):
        check(ops.health.query(account_id=owner, entity='all', limit=1))
        if parent.is_symlink() or target.parent.is_symlink():
            raise HealthError('OUTPUT_SCOPE', 'Dashboard directories cannot be symlinks')
        private_directory(parent)
        atomic_write(target, content, rollback_on_error=True)
    return dict(path=str(target), account_id=owner, timezone=timezone or 'local', latest_date=latest,
                data_revision=revisions[0], coverage_revision=revisions[1])
