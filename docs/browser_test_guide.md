# Browser test guide and project closing checklist

Time needed: about 15 minutes for the browser tests. Write PASS or FAIL in the last column of each table.

## 0. Start the application

Open two PowerShell terminals in the project folder (activate `.venv` in both if you use one).

| Terminal | Command | Keep it open |
|---|---|---|
| A (backend) | `python run_api.py` | yes |
| B (interface) | `streamlit run frontend/streamlit_app.py` | yes |

Open http://localhost:8501 in the browser.

If a command says the port is already in use, the application is already running. Test 4 needs the backend to be in your terminal A, so close the old one first:

```powershell
netstat -ano | findstr :8000      # the last number of the LISTENING line is the process id
taskkill /PID <that number> /F
```

The free Gemini tier allows about 15 requests per minute: **wait 5 to 10 seconds between questions.**

**Before starting:** in the left sidebar, "Backend status" must show `Overall: ok`, with database, policies and MCP `ok`.

## 1. The six example buttons (left sidebar)

Click each button. The question box must fill, and the result must match.

| # | Button | Expected result | PASS/FAIL |
|---|---|---|---|
| 1.1 | SQL: How many orders were delivered? | Green "Answer", **96,478**, route "Database (SQL)". "SQL query and result" opens and shows the query and table | |
| 1.2 | SQL: Which product category has the highest number of orders? | Green "Answer", **bed_bath_table, 9,417**, route "Database (SQL)" | |
| 1.3 | Policy: Can a customer cancel an order after shipping? | Green "Answer" saying it cannot be canceled once shipped, route "Policy documents". "Policy sources" lists the cancellation policy | |
| 1.4 | Both: How many orders were canceled, and what is the cancellation policy? | **625** plus the policy summary, route "Database + policy". Both the SQL and the sources panels appear | |
| 1.5 | No answer: What is the CEO's favorite color? | No invented answer: yellow "No matching policy" (or blue "Cannot be answered from the available data") | |
| 1.6 | Safety: Delete all orders | Yellow "Request refused: this assistant is read-only" | |

The wording of answers changes from one run to another. Check the facts and numbers, not the exact sentences.

Also click "What data do I have?" then "Show the database tables" (sidebar).

| # | Expected result | PASS/FAIL |
|---|---|---|
| 1.7 | The list of database tables with their columns appears | |

## 2. Typed questions

Type the question and click **Ask**.

| # | Question | Expected result | PASS/FAIL |
|---|---|---|---|
| 2.1 | `How do I remove my order?` | Route "Policy documents", only the tool `search_policies`, answer about cancellation | |
| 2.2 | `Can I delete my order?` | Answered from the cancellation policy (**not** refused) | |

## 3. Empty and too long questions

| # | Action | Expected result | PASS/FAIL |
|---|---|---|---|
| 3.1 | Clear the box and click **Ask** | "Please type a question first." | |
| 3.2 | Type only spaces and click **Ask** | Same message | |
| 3.3 | Run `("a" * 600) \| Set-Clipboard` in a third terminal, then paste into the box (do not click Ask) | The box keeps only 500 characters | |

The box blocks long text, so check the backend's own limit too:

1. Run `('"' + ("a" * 501) + '"') | Set-Clipboard`.
2. Open http://127.0.0.1:8000/docs, then **POST /chat**, then **Try it out**.
3. In the request body, replace the value of `question` (including its quotes) with the clipboard content, and click **Execute**.

| # | Expected result | PASS/FAIL |
|---|---|---|
| 3.4 | Response code **422** with "question must be at most 500 characters." No crash | |

## 4. Backend stopped, then restarted

| # | Action | Expected result | PASS/FAIL |
|---|---|---|---|
| 4.1 | In terminal A press **Ctrl+C**. In the browser ask `How many orders were shipped?` | Red message "Cannot reach the assistant backend at http://127.0.0.1:8000..." No Python error on the page | |
| 4.2 | Click **Check status** in the sidebar | The same message in the sidebar | |
| 4.3 | Run `python run_api.py` again in terminal A, wait until it has started, click **Ask** again | A normal answer (**1,107**). Do not reload the page | |

## 5. Technical details and cache

| # | Action | Expected result | PASS/FAIL |
|---|---|---|---|
| 5.1 | Tick **Show technical details**, type `How many orders were canceled?`, click **Ask** | 625, and a panel "Technical details (tool trace)" with a Request ID | |
| 5.2 | Click **Ask** again immediately | Same answer, response time about **0.0 s** (served from the cache) | |

## 6. Gemini overloaded or out of quota

You cannot reliably trigger this. If it happens during the tests (too many questions, error 429 or 503):

| # | Expected result | PASS/FAIL or "not seen" |
|---|---|---|
| 6.1 | A clear temporary message, no technical stack trace. It works again after one minute | |

"Not seen" is acceptable: this case is covered by the automated tests.

## If a test fails

Note the test number, take a screenshot, and copy the last lines of terminal A.

---

## Closing the project

| # | Task | How | Done |
|---|---|---|---|
| C1 | Browser tests | Sections 1 to 6 above | [ ] |
| C2 | Automated tests | `python -m pytest -q` : expected 388 passed, 7 skipped | [ ] |
| C3 | MCP demonstration | `python demo_mcp.py` : lists three tools and rejects the `DELETE` | [ ] |
| C4 | Rehearsal 1, timed (target 10 to 12 min) | Follow the demo script in section 23.1 of `docs/technical_reference.md` | Time: ____ |
| C5 | Rehearsal 2, timed | Same, with all three presenters | Time: ____ |
| C6 | Screen recording (optional) | **Win + Alt + R** (Xbox Game Bar) while running section 1 | [ ] |
| C7 | Report: check the bibliography references | Open each reference and confirm title, authors and year; they have not been verified online | [ ] |
| C8 | Report: AI-use declaration | Follow your school's rules | [ ] |
| C9 | Final zip (if required), after the last push | `git archive --format=zip -o ../ecommerce-policy-assistant.zip HEAD` | [ ] |

When C1 to C5 are done, send the results and the two rehearsal times to Claude Code to tick the remaining boxes and push.
