# AI log

What AI was used for, what it got wrong, and what I changed or rejected.

## Used for

| When | Tool | Used for |
|---|---|---|
| 27 Dec | Claude | Reading the brief and checking the official data |
| 27 Dec | Claude | Project structure, written rules and design direction |
| 28 Dec | Claude Code | Writing the pipeline, guard, API, page and tests from those rules |
| 28 Dec | Claude Code | Editing the demo video: cuts, captions, graphics, music and sound effects. The screen recordings and the voice are mine |

## Got wrong, changed or rejected

| When | What AI produced | What was wrong | What changed |
|---|---|---|---|
| 27 Dec | An example query for the main question | It left out the age limit and the "after metformin" condition | Added both conditions to the written rules |
| 27 Dec | A plan with fixed filters only | I pointed out that researchers think in plain questions | Added a question box. AI only fills in filters, code still counts |
| 27 Dec | A plan using the Claude API | I chose Gemini | Switched to Gemini |
| 28 Dec | Data rules with three unit traps | It missed a fourth. 12,773 total protein results say `g/dL` but hold g/L values, 60 to 80 | Found by looking at the spread of each lab before writing the rules. Added a rule tied to a value range |
| 28 Dec | A leak check that searched the database file once per ID | Correct but took 80 seconds | Search once for all IDs together |
| 28 Dec | A cleaning report that hid small patient counts | "Rows in" minus the public number of patients still gave the hidden number away | If one patient number must be hidden, all are, except the public total |
| 28 Dec | The first file loader | It crashed on a file that was not UTF-8 text | Such lines are now removed and counted like any other bad row, with a test |
| 28 Dec | The first Gemini call | On a used-up limit the SDK tried five times, wasting quota | One attempt only. Checked against a fake server |
| 28 Dec | A filter form that reset gender with `value = ""` | Chrome ignores it, so "Women" stayed selected after "challenge question" and "Clear". I found it by hand. The automated browser checks had missed it | Each radio is now set directly, and every active filter shows as a chip |
| 28 Dec | A pale, flat page | I rejected it as basic, with weak 3D | Dark stage, deeper globe, drag to turn |
| 28 Dec | A dark navy page with glowing dots and very large headings | I rejected it: it looked like any AI product and the text was far too big | Off-white journal look, one green accent, serif headings at 48px or less |
| 28 Dec | A first proposal and video script | I rejected both: the proposal did not follow a proposal format, and some lines in the script claimed too much | Proposal rebuilt around objectives and results. Script reduced to what the screen shows |
| 28 Dec | A proposal PDF with green headings and the page's serif font | I rejected it: a formal document should be black, in a standard font | Black text, Times New Roman, one page |
