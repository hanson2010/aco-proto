# Inputs for the design stage

Ideas from the overview that are not requirements. Nothing here is decided.

- **Do not build:** time-series storage, log search, dashboards, LLM serving or job schedulers.
  The decision for SQLite must be weighed against this for metrics and logs.
- **Interfaces:** query resources and impact; send events; read incident evidence; propose, approve,
  run and check actions; create reviews; read the remaining availability allowance.
- **Extension points:** one interface each for data sources, analysers and actions.
- **LLM tools:** query metrics, search logs, read relations, compare changes, list runbooks, create
  work orders. The overview suggests the Model Context Protocol (MCP), one entry point, fixed steps
  and at most 5 specialised agents at once. Creating work orders must go through ACO's own rules,
  because the LLM has read access only.
- **Trend methods:** median and deviation, moving averages, daily patterns, isolation forest; RL for
  detection only; a simple rule chooses the moment to step in, as decided by the user. Detection fits RL as a repeated
  choice between "warn now" and "wait", with a penalty for false, late and missed warnings.
- **Notification channels:** WeCom, DingTalk, email, webhook. The prototype can simulate them.
- **Domestic platforms:** airports use Kylin operating systems and Dameng or Kingbase databases.
- **Larger scale:** more than 3,000 resources, 10,000 measuring points and 1 million events a day.
- **Baggage data model:** an early-bag storage system in the public sources uses tables for bags,
  storage positions, equipment state, transport tasks and equipment condition.
- **Real equipment:** needs written approval, a separate switch and clear responsibility.
