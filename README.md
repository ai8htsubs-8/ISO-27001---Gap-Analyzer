# ISO 27001 Gap Analyzer

A local checklist and reporting tool for reviewing implementation status against the repository's ISO 27001:2022 control catalog. Use the browser interface to explore 93 controls, record your progress, and export a report, or run the same gap calculation from the command line.

**Python 3.10+ · Standard library only · Local browser interface · JSON and Markdown reports**

The tool records self-reported implementation status. Its coverage percentage is a checklist count; it does not verify control effectiveness, compliance, or certification.

## Start locally

Install Python 3.10 or newer and Git, then run:

```sh
git clone https://github.com/ai8htsubs-8/ISO-27001---Gap-Analyzer.git
cd ISO-27001---Gap-Analyzer
python -X utf8 web_app.py
```

Open **http://localhost:8000** in your browser. No packages, API keys, or accounts are required. On systems where Python is named `python3`, use that command in place of `python`.

Keep the terminal running while you use the app. Press **Ctrl+C** in that terminal to stop the server. If port 8000 is already in use:

```sh
python -X utf8 web_app.py --port 8080
```

Then open **http://localhost:8080**. The server binds to `127.0.0.1` and accepts local requests only; it is intended for use on your own computer.

## Use the browser app

1. Start with **ISO 27001:2022 · 93 controls**. A fresh assessment has all controls unchecked: **0 implemented, 93 open gaps, 0% coverage**.
2. Search by control ID, title, or domain. Filter the checklist to show all controls, open gaps, or implemented controls.
3. Check implemented controls, or choose **Import JSON** to load an implementation file. Import replaces the current checklist; omitted controls become unimplemented.
4. Choose **Run analysis** after changing the checklist. The report downloads reflect the latest completed analysis.
5. Download a **JSON report** for structured results or a **Markdown report** for a readable review. You can import a downloaded JSON report back into the browser app.

Browser drafts are restored on later visits. **Reset assessment** clears this app's saved drafts for both control sets in the current browser origin and returns to the blank 93-control assessment. It does not delete files you have downloaded.

The **Bundled demo · 5 controls** option is an optional example with fictional implementation status. Select it deliberately to try the interface; it is not the full 2022 catalog or an assessment of your organization.

## Run from the command line

Use the full 2022 control-ID file and blank implementation template explicitly:

```sh
python -X utf8 gap_analyzer.py --controls iso27001_required_controls_2022.json --implementation iso27001_implemented_template_2022.json
```

This starts with all 93 controls marked `false` and writes:

- `reports/gap_report.json`: metadata, summary counts, individual results, and gap IDs.
- `reports/gap_report.md`: summary, gap list, and a full results table.

The CLI also uses the full 2022 control set when `--controls` is omitted. The root `implemented_controls.json` and the 2022 implementation template both start blank.

For your own assessment, save a copy of the implementation template under `.local/`, update its `true`/`false` values, and pass the copy to `--implementation`. Choose different report paths with `--out-json` and `--out-md`:

```sh
python -X utf8 gap_analyzer.py --controls iso27001_required_controls_2022.json --implementation .local/implementation.json --out-json reports/my-assessment.json --out-md reports/my-assessment.md
```

The CLI creates report directories as needed and overwrites files at the selected output paths. A completed analysis exits successfully even when gaps exist. Invalid input produces a nonzero exit; unknown implementation IDs produce warnings and do not count toward coverage.

To run the optional five-control demo instead:

```sh
python -X utf8 gap_analyzer.py --controls samples/iso_27001_controls.json --implementation samples/implemented_controls.json --out-json reports/demo.json --out-md reports/demo.md
```

## JSON input formats

Both browser import and CLI implementation input support these three forms. IDs listed in an array are implemented; unlisted controls are gaps.

| Format | Example |
| --- | --- |
| ID-to-boolean map | `{"A.5.1": true, "A.5.2": false}` |
| Array of implemented IDs | `["A.5.1", "A.5.3"]` |
| Object containing implemented IDs | `{"controls": ["A.5.1", "A.5.3"]}` |

Use JSON booleans (`true` and `false`), not strings such as `"yes"`. The boolean map is the recommended starting format and can express a completely blank assessment. The browser also accepts a JSON report exported by this app; report import is not a CLI implementation format. Browser imports are limited to 1 MB.

The CLI's `--controls` input supports an array of IDs, an object containing `"controls": [IDs]`, or an ID-to-metadata map such as:

```json
{
  "A.5.1": { "title": "Policies for information security" },
  "A.5.2": { "title": "Information security roles and responsibilities" }
}
```

Use `iso27001_required_controls_2022.json` for the full CLI assessment. The browser's `iso27001_controls_catalog_2022.json` contains a list of objects and is not a supported CLI controls input.

## Local data and generated files

- Drafts persist in browser `localStorage`, separately for each control set. They belong to the current browser profile and origin: switching between `localhost` and `127.0.0.1`, or changing the port, uses separate storage. If storage is unavailable, changes last only for the current session.
- Analysis runs on the Python server on your computer. There is no database, account system, or external service. The server does not persist assessment drafts or modify the bundled input files. Markdown rendering uses a temporary file that is removed after the report is prepared.
- Browser exports are saved through your browser's download flow. CLI exports are written to the paths you select. Stopping the server does not erase browser drafts or downloaded reports.
- Keep personal inputs in `.local/`. Generated `reports/`, logs, `.local/`, environment files, and database files are excluded from version control. Keep assessment data out of commits; the bundled templates and `samples/` are reusable examples.

## Project files

```text
web_app.py                                Local HTTP server and analysis API
gap_analyzer.py                           CLI, gap calculation, report rendering
web/                                      Browser HTML, CSS, and JavaScript
iso27001_controls_catalog_2022.json        Browser catalog with titles and domains
iso27001_required_controls_2022.json       Full 2022 control set for the CLI
iso27001_implemented_template_2022.json    Blank implementation map (93 false values)
samples/                                  Optional five-control demo inputs
tests/                                    Automated checks
reports/                                  Generated CLI reports (ignored)
LICENSE                                   MIT license and original attribution
```

## Run the checks

From the repository directory:

```sh
python -X utf8 -m unittest discover -s tests -v
```

The tests use the Python standard library and start their own local test server; you do not need to start `web_app.py` first. GitHub Actions runs the checks without publishing generated reports or committing assessment output.

## License

Distributed under the [MIT License](LICENSE). Original copyright: **2025 P_V_U_Divakar**. Retain the license and copyright notice when redistributing the software.
