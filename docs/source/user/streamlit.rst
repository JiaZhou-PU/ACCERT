ACCERT Cost Explorer Streamlit Demo
===================================

ACCERT includes a lightweight Streamlit demonstration for the existing IAT and
CRT calculation workflows. It is a browser interface only; the scientific
calculations continue to run through the existing ACCERT Python modules.

Local launch
------------

From the repository root, install the project dependencies and start the app:

.. code-block:: bash

   python -m pip install -r requirements.txt
   python -m streamlit run streamlit_app.py

The app opens the ``ACCERT Cost Explorer`` page in a browser. Choose one of
the following workflows from the sidebar:

* **IAT Only**: apply country adjustment factors to standalone OCC scenarios,
  built-in ACCERT baselines, ATB cases, or an uploaded ACCERT output CSV.
* **CRT Only**: run the existing CRT model for a supported reactor baseline and
  review FOAK, NOAK, OCC, TCI, and ITC-related results.
* **Combined IAT + CRT**: pass an IAT-adjusted baseline into the existing CRT
  workflow for a connected country-adjusted deployment case.

Use **Run analysis** to submit the form. Changing controls does not run a
calculation. Results include summary values, interactive charts, tables, and
CSV/PNG download buttons where the existing workflow produces those files.

Deployment notes
----------------

The application entry point is ``streamlit_app.py`` and the dependencies are
listed in the repository's ``requirements.txt``. Repository-relative ACCERT
data files are used for built-in cases. Public deployment requires repository
access, an approved hosting configuration, and review of any uploaded or
non-public data before publishing.
