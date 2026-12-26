# ReportingData AI

Private development repository for the WhatsApp reporting project.

## Project code

The application source is under `WhatsApp_3Agent_AI_System/`:

- `05_agents/agent1_intake/agent1.py` reads chat exports, parses messages, and stores results in the local database.
- `10_src/parsing/whatsapp_parser.py` parses WhatsApp exports.
- `10_src/database/db.py` creates and connects to the local SQLite database.
- `05_agents/agent2_dashboard/update_dashboard.py` updates dashboard data and reports.
- `09_automation/run_agent1.bat` runs the intake preview and, after confirmation, imports data locally.

The setup scripts beside this README create the folder structure and local Python environment.

## Data handling

Raw WhatsApp exports, employee attendance/reporting data, spreadsheets, databases, generated output, logs, and the Python virtual environment are intentionally excluded from Git. Keep those files on your PC or approved company storage, and do not force-add them to this repository.

Before committing, review `git status` and `git diff --cached` to verify that only source code and documentation are staged.
