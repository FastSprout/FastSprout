# Design

Retain discovered entry points under their distribution and entry-point names. Check facade ambiguity only for selected or required packages, and check implementation ambiguity only when loading that implementation. This preserves errors for required packages and leaves unused metadata unrelated to the selected graph.
