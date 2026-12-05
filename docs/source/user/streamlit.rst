ACCERT IAT and CRT Streamlit Demo
=================================

ACCERT includes a Streamlit host for the existing IAT and CRT browser GUI. The
web version reuses the canonical GUI's HTML, CSS, JavaScript, field identifiers,
payload generation, result cards, tables, and interactive charts. Scientific
calculations continue to run through the existing ACCERT Python modules and
the same ``run_workflow()`` entry point.

Local launch
------------

From the repository root, install the project dependencies and start the app:

.. code-block:: bash

   python -m pip install -r requirements.txt
   python -m streamlit run streamlit_app.py

Python 3.10 or newer is required, and Python 3.12 is the tested version. The
app opens the same three-step interface as the local GUI. Choose one of the
following workflows:

* **IAT Only**: apply country adjustment factors to standalone OCC scenarios,
  built-in ACCERT baselines, ATB cases, or an uploaded ACCERT output CSV.
* **CRT Only**: run the existing CRT model for a supported reactor baseline and
  review FOAK, NOAK, OCC, TCI, and ITC-related results.
* **IAT then CRT**: pass an IAT-adjusted baseline into the existing CRT
  workflow for a connected country-adjusted deployment case.

Use **Run analysis** to submit the form. Changing controls does not run a
calculation. Results include the same summary values, interactive charts,
tables, tooltips, hatching, and CSV/PNG downloads as the local GUI. Repeating
an identical submitted payload in the same session does not rerun the model.

CRT lever presets
-----------------

The advanced CRT section includes a compact **Lever Preset** selector for the
default inputs and four illustrative AP1000 study scenarios: China Benchmark,
U.S. Fast Learning, U.S. Medium Transferability, and U.S. Low Transferability.
The scenarios reproduce the unit-specific assumptions documented in the FY26
EMANES-6 final report, *International Nuclear Construction Cost Comparison
Using an Integrated ACCERT Framework* (July 15, 2026), Appendix B, Figures
B-7-2 through B-7-5.

In the connected IAT then CRT workflow, selecting AP1000 and China initializes
the China Benchmark preset. Other countries retain the default CRT levers
unless a user explicitly selects a study scenario. Editing a populated lever
marks the selection **Custom (from ...)** and preserves the edited values
across normal Streamlit reruns.

These presets are illustrative study configurations, not forecasts. They are
calibrated to the report's AP1000 cases and are not automatically applied to
HTGR, SFR, SMR, or other reactor technologies. Selecting one manually for a
different technology keeps it editable and labels it as AP1000-based.

Shared implementation
---------------------

``tutorial/gui/crt_iat_gui.py`` remains the source of truth for the interface
and workflow behavior. ``tutorial/gui/streamlit_component.py`` adapts those
shared assets to an isolated Streamlit component, while ``streamlit_app.py``
passes submitted payloads to ``run_workflow()`` and returns results to the
component. Generated local files are converted to browser-downloadable data
URLs by the hosting layer.

This thin-host structure follows the useful parts of the MOUSE Streamlit
reference architecture: keep research calculations in their existing Python
modules, keep web hosting separate from model computation, and resolve
dependencies and data from the repository rather than from machine-specific
paths. ACCERT uses Streamlit session state for request identity and completed
results; it does not copy scientific formulas or maintain a second set of GUI
controls in Streamlit.

The public hosting boundary accepts only the fields produced by the shared GUI.
Packaged baseline paths are derived on the server, uploaded CSVs are limited to
5 MB and 10,000 rows, and CRT runs are limited to 100 firm orders. Generated
files are isolated by Streamlit session before being converted to downloads;
server filesystem paths are not returned to the browser. The server uses a
private temporary artifact root and removes expired or oldest inactive sessions
when age, session-count, or disk-use limits are reached.

Streamlit Community Cloud
-------------------------

Create a Community Cloud app with these settings:

* **Repository:** the GitHub repository containing ACCERT.
* **Branch:** the branch containing this implementation for a preview, or the
  repository's approved deployment branch after review and merge.
* **Main file path:** ``streamlit_app.py``.
* **Dependencies:** the root ``requirements.txt`` is detected automatically.
* **Python:** use Python 3.12 when selecting a runtime version.

No secrets are required for the built-in public datasets. Repository-relative
ACCERT data files and configuration are available to both the local and hosted
application. A public deployment still requires repository access, approval of
the deployment branch, and review of any uploaded or non-public data. These
instructions prepare the app for deployment; they do not publish it.
