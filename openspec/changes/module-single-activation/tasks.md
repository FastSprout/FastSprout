## Implementation

- [x] Reject repeated Module entry throughout startup, active use, and cleanup in one context.
- [x] Verify independent contexts, inherited contexts after closure, later entry, and failed startup.
- [x] Check the complete Boot graph for existing activations before opening any module resources.
