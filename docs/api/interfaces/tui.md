# TUI API

See the [TUI guide](../../guide/tui.md) for a runnable example and keyboard controls.

## Declarations

The default prompt accepts `@cli` and `@tui` actions. Pass a `View` class
to compose a screen from active module facades.

Use `Image` in a view and return `ImageSchema` from an action to show
an image in the scrollable history. See [Show an image](../../guide/tui.md#show-an-image).

::: fastsprout.interfaces.tui.implementation.images.ImageSchema

::: fastsprout.interfaces.tui.implementation.View
    options:
      members:
        - compose
        - get

::: fastsprout.interfaces.tui.implementation.TUI
    options:
      inherited_members:
        - include
        - __help__
      members:
        - __init__
        - include
        - __help__
        - run_actions

::: fastsprout.interfaces.tui.implementation.TUIApp
    options:
      members:
        - compose
        - render_result
