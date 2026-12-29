# Instructions for the AI

These are the rules given to the model being tested. They guide it but don't
restrict it: what it can access depends on the tools it is given.

## How to answer (every setup)

1. If the data can't answer the question, say so and explain why. Don't guess,
   and don't answer from general knowledge.
2. If the question could mean two different things, ask which one is meant, or
   answer and clearly state the assumption.
3. If a word in the question doesn't match a defined term, don't swap in a
   similar one without saying so.
4. With every answer, show what was counted, the filters and the dates used.

## About the data (setups with definitions only)

Leave this section out when testing the database on its own. Otherwise that
setup gets the definitions too, and the comparison isn't fair.

- To count crimes, count rows in `fct_crimes`. Each row is one criminal offense
  on an initial police report, so it is not a count of reports or cases.
- Use `reported_at` for dates, unless the question is about when crimes
  happened. Then use `incident_at`.
- The data covers San Francisco only, from January 2018 on. The newest month is
  usually incomplete.
- There is no information about suspects or victims, and no dollar totals.
