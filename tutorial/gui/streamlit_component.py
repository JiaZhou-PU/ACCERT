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
    body = _extract(r"<body>(.*?)</body>", source, "body")
    browser_javascript = _extract(r"<script>(.*?)</script>", body, "script")
    html = re.sub(r"<script>.*?</script>", "", body, flags=re.DOTALL | re.IGNORECASE).strip()
    javascript = f"""
export default function(component) {{
  const {{ data, setTriggerValue }} = component;
  window.ACCERT_SUBMIT_WORKFLOW = (payload) => setTriggerValue('run_payload', payload);

{browser_javascript}

  if (data && data.result) {{
    render(data.result);
    $("status").firstChild.textContent = "Complete";
    setProcessingStage("complete", "Complete");
    setWorkflowStep(3);
  }}

  return () => {{
    delete window.ACCERT_SUBMIT_WORKFLOW;
  }};
}}
""".strip()
    return html, css, javascript
