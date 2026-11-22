# Design

Run each lazy stream step and cleanup in the same copied context using asyncio tasks. Preserve error forwarding and do not prefetch.
