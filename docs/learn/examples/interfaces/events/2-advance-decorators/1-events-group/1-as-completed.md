# 1. As Completed

<!-- example-source: examples/interfaces/events/02_advance_decorators/01_events_group/01_as_completed.py -->

Handle several event types and consume states as they complete.

## Source

```{.python}
--8<-- "examples/interfaces/events/02_advance_decorators/01_events_group/01_as_completed.py"
```

## Result

```text
HeroEvent type: <class '__main__.HeroAEvent'>
HeroEvent type: <class '__main__.HeroBEvent'>
HeroEvent type: <class '__main__.HeroCEvent'>
HeroEvent type: <class '__main__.HeroDEvent'>
HeroEvent type: <class '__main__.HeroEEvent'>
HeroEvent type: <class '__main__.HeroFEvent'>
Event Results: ['HeroAEvent', 'HeroBEvent', 'HeroCEvent', 'HeroDEvent', 'HeroEEvent', 'HeroFEvent']
```
