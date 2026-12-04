"""Shared ACCERT GUI assets adapted for Streamlit Components v2."""

from __future__ import annotations

import re

from tutorial.gui.crt_iat_gui import render_gui_html


def _extract(pattern: str, source: str, label: str) -> str:
    match = re.search(pattern, source, flags=re.DOTALL | re.IGNORECASE)
    if match is None:
        raise ValueError(f"Canonical ACCERT GUI is missing its {label} section")
    return match.group(1).strip()


def streamlit_component_assets() -> tuple[str, str, str]:
    """Return canonical GUI HTML, CSS, and a Streamlit-aware JS module."""
    source = render_gui_html()
    css = _extract(r"<style>(.*?)</style>", source, "style")
    css = css.replace(":root {", ":host {", 1).replace("body {", ":host {", 1)
    body = _extract(r"<body>(.*?)</body>", source, "body")
    browser_javascript = _extract(r"<script>(.*?)</script>", body, "script")
    html = re.sub(r"<script>.*?</script>", "", body, flags=re.DOTALL | re.IGNORECASE).strip()
    javascript = f"""
export default function(component) {{
  const {{ data, setTriggerValue, parentElement }} = component;
  const submitWorkflow = (payload) => setTriggerValue('run_payload', payload);
  window.ACCERT_SUBMIT_WORKFLOW = submitWorkflow;

  if (!parentElement.__accertApi) {{
    const ownerDocument = parentElement.ownerDocument;
    const document = {{
      getElementById: (id) => parentElement.getElementById(id),
      querySelector: (selector) => parentElement.querySelector(selector),
      querySelectorAll: (selector) => parentElement.querySelectorAll(selector),
      createElement: (tagName) => ownerDocument.createElement(tagName),
      addEventListener: (...args) => parentElement.addEventListener(...args),
    }};

{browser_javascript}

    parentElement.__accertApi = {{ render, $, esc, setProcessingStage, setWorkflowStep }};
  }}

  const api = parentElement.__accertApi;
  if (data && data.error) {{
    api.$("status").className = "status error";
    api.$("status").firstChild.textContent = "Run failed";
    api.setProcessingStage("error", "Run failed");
    api.$("result").innerHTML = `<div class="empty-state error-state"><div><h2>Run failed</h2><p>${{api.esc(data.error)}}</p><p>Review the inputs and try again.</p></div></div>`;
  }} else if (data && data.result) {{
    api.render(data.result);
    api.$("status").firstChild.textContent = "Complete";
    api.setProcessingStage("complete", "Complete");
    api.setWorkflowStep(3);
  }}

  return () => {{
    if (window.ACCERT_SUBMIT_WORKFLOW === submitWorkflow) {{
      delete window.ACCERT_SUBMIT_WORKFLOW;
    }}
  }};
}}
""".strip()
    return html, css, javascript
