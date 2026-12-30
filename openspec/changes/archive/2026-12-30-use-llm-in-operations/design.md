## Context

A run steps through simulated time and must give repeatable results. An LLM takes seconds to minutes, can fail, and never
answers twice in the same way.

## Goals / Non-Goals

Goals: use the LLM where the rules reach their limit; make its part visible; let people ask from every page.
Non-goals: answers that change a ranking, confirm a cause or run an action; asking from runs of the command line.

## Decisions

1. **Beside the run.** A thread of the web server looks every 2 seconds at the incidents of the run and asks for one at a time.
   The run never waits. It goes on after the run has ended or stopped, until nothing is left to ask.
2. **When.** Only when alerts have settled. For the cause: when a person has to find it, by the same rule as for the
   confirmation. For an action: when the cause is settled, it is not safety-critical, and no action waits, goes on or helped.
3. **Once.** Each task once for an incident, also after a failed answer, and at most `by_itself` incidents a run. This
   bounds cost and data sent.
4. **As ACO.** Such a use is recorded as asked by ACO, which sees what a viewer sees, since everybody reads the answer. The
   name "ACO" typed by a person gives no rights.
5. **Effect on the run.** An explanation changes nothing unless it contradicts a cause that the learned method alone found, which
   a person has to confirm anyway. A suggested runbook that fits becomes a proposal, which always needs an admin.
6. **Language.** That of the person who started the run; anybody can ask again in their own.
7. **Conversation.** The last 3 questions and answers of the same person go along as context, never as evidence.

## Risks / Trade-offs

- A restart of the server loses questions that ACO had not asked yet; people can still ask.
- The conversation in the panel lasts until the page is reloaded; the answers stay in the database.
