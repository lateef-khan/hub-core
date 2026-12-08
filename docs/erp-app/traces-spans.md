# Spans of any system on the Traces page

[The Traces page](traces-page.md) reads every span by OpenTelemetry's own data model and semantic conventions, as the
[day files](traces-shipping.md#the-columns) store it. It needs nothing only the ERP's converter writes, so a span of
another system shows the same way as the ERP's (`frontend/src/pages/traces/lib/duck.js`, `makeRuns`):

- **A trace's entry span** is a span with no parent, or whose parent is not among the loaded spans of its trace. So
  a trace whose root is in another system (its first span has a remote parent) still has a row. A trace can have more
  than one, but it has one row: its first entry span, its first root by start, else its first span whose parent is
  not loaded. A child span is any other span of the trace, another entry span too.
- **The operation** is the entry span's `code.function.name`, else its name, OpenTelemetry's operation name. It is
  never empty. An ERP row keeps its method.
- **The kind** is OpenTelemetry's span kind in words: Server, Client, Producer, Consumer, Internal.
- **The ERP's extras** are filled only on the ERP's own rows, found by their instrumentation scope, `hub_erp.traces`,
  which the converter always sets (the service name can change with `OTEL_SERVICE_NAME`): the ERP kind ("Job run" for
  a CONSUMER span, "API call" for a SERVER span), the wait, scheduled, started by, the request id and the Error Log
  link. Every other row has them empty.
