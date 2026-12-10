# Design Decisions

## Chaos injection belongs at the agent-wiring boundary

**Status:** Accepted  
**Date:** 2026-12-05

### Decision

Apply chaos by wrapping tools when they are wired into an agent, rather than
decorating the tool implementations with `@with_chaos`.

The tools remain focused on application behavior. The reliability harness owns
fault injection and can choose which tools and agent graphs participate in an
experiment.

The existing `ContextVar`-backed `ChaosConfig` supplies request/task-local
configuration. A wiring-level wrapper reads that configuration when a wrapped
tool is invoked and restores no global mutable state.

### Rationale

- Chaos remains isolated from production tool implementations.
- The same tool can be reused by clean and chaos-enabled agents.
- Experiment scope is explicit at the graph-construction boundary.
- A single adapter can preserve tool metadata and provide consistent tracing,
  fault accounting, and future circuit-breaker behavior.
- The design can evolve toward per-tool policies, fault budgets, and CI/CD SLO
  gates without changing business logic.

### Rejected alternative

Decorating each tool with `@with_chaos` would be convenient, but would make
chaos behavior implicit for every caller. It also introduces decorator-order
and metadata risks with LangChain tools, and makes it easier for an unrelated
agent or test to inherit an experiment unintentionally.

### Consequences

- Agent wiring must consistently use the chaos wrapper when an experiment is
  intended.
- Direct calls to an unwrapped base tool intentionally bypass chaos.
- The wrapper must preserve LangChain tool names, descriptions, schemas, and
  sync/async invocation behavior.
- Production wiring can omit the wrapper while sharing the same base tools.

### Follow-up shape

Prefer a centralized helper such as:

```python
def with_chaos(tool):
    ...


def build_tools(base_tools, *, chaos_enabled: bool = False):
    return [with_chaos(tool) for tool in base_tools] if chaos_enabled else base_tools
```

`chaos_enabled` should eventually be supplemented by per-tool policy and
fault-selection fields in `ChaosConfig`.
