# Boot API

Pass interface groups and their shared modules to `Boot`. For example,
`Boot(console, network, modules=(catalog, orders))` activates both modules
once. A group with its own selection uses that selection instead. Use
`internal=(billing,)` to configure a private dependency.

For compatibility, a standalone adapter still selects public modules through
`include()` and treats `modules=` as private dependencies.
See the [runnable example](../learn/examples/modular/index.md).

Use `boot.launch()` for a synchronous [console script](../guide/console.md).
Use `await boot.run()` inside an existing event loop.

::: fastsprout.boot
    options:
      show_root_heading: false
      show_root_toc_entry: false
      members:
        - Boot
        - Bootable
        - Adapterable
        - Hostable
