# 3. Event Group In Bus

<!-- example-source: examples/interfaces/events/02_advance_decorators/01_events_group/03_event_group_in_bus.py -->

Publish an event group and consume its completed states.

## Source

```{.python}
--8<-- "examples/interfaces/events/02_advance_decorators/01_events_group/03_event_group_in_bus.py"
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
