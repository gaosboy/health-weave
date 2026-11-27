from html import escape
import json
from ...language.models import document


class HtmlReport:
    contract_version = '1'
    renderer_id = 'html'
    version = '1'

    def render(self, result):
        label = 'Synthetic demonstration' if result.values['synthetic'] else 'Health observations'
        rows = ''.join('<tr><th>' + escape(key) + '</th><td>' + escape(str(value)) + '</td></tr>' for key, value in result.values.items())
        details = escape(json.dumps(document(result), ensure_ascii=False, indent=2))
        return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Observation summary</title>'
                '<h1>' + label + '</h1><p>Owner: ' + escape(result.account_id) + '</p><table>' + rows +
                '</table><details><summary>Input and provenance metadata</summary><pre>' + details + '</pre></details></html>').encode()
