# Publish and subscribe to events

Import event types, decorators, and the bus from `fastsprout.interfaces.events`.
Projects upgrading from 0.3 should update broker imports to
`fastsprout.interfaces.events.backend` as well. The installation extras stay the same.

```bash
pip install 'fastsprout[events]'
```

Name each event class with the `Event` suffix, for example `OrderConfirmedEvent`.
The `event-class-name` rule also checks subclasses of custom events.

Use `@pub` to publish the event an action returns and `@sub` to register a
handler. Both decorators use the same `EventBus`. The default broker delivers
events in memory.

<!-- example-source: docs_src/interfaces/events/pub_sub.py -->

```{.python}
--8<-- "docs_src/interfaces/events/pub_sub.py"
```

Save the example as `pub_sub.py` and run it:

```bash
python pub_sub.py
```

## Result

```text
Welcome sent to ada@example.com
```

## Handle an event from a REST request

Save this example as `messaging.py` next to a `pyproject.toml` with
`[project]` version `0.1.0`. The module name and major version determine the URL.

```{.python}
--8<-- "examples/boot/messaging.py"
```

```bash
pip install 'fastsprout[rest,events]'
fastsprout boot run --application messaging:boot
```

In another terminal, submit an order.

```bash
curl -X POST http://127.0.0.1:8000/api/messaging/v0/submit \
  -H 'Content-Type: application/json' -d '{"quantity":3}'
```

The worker prints `Ordered 3 items`. Each activation gets its own bus.
Boot registers subscribers before accepting requests and waits for active
handlers before releasing the module. To use a broker, pass a factory
that creates a fresh `EventBus` to `Events`. An explicit `@sub(..., bus=bus)`
stays on that bus and you manage its lifetime.

## Use an event as an action input

Use `@event(OrderEvent)` on an action to subscribe when Messaging starts.
The [catalog example](mcp.md#share-an-action-with-rest-and-events) accepts
a `QuoteRequestSchema`. FastSprout validates the event fields against that
schema and injects the module's settings. A handler that accepts the event
itself gets the original instance, including its event ID.

Inside an action that receives `bus: EventBus = Depends()`, publish an order
and wait for its result.

```python
state = await bus.publish(OrderEvent(quantity=2))
result = await state.wait(timeout=2)
done, pending = result
```

`done` contains successful replies. Inspect `result.errors` for validation or
handler failures. A timeout leaves unfinished deliveries in `pending`.
You can also subscribe a no-input action to trigger it on every matching event.
[Run the typed reply example](../learn/examples/interfaces/events/3-bus/5-action-input.md)
to see the publisher and subscriber together.

## Finish a receipt before CLI exit

Save this as `dispatch.py`. The command publishes an order and returns.
The first queue confirms the order by publishing a receipt. Boot keeps both
queues open until the second queue prints the receipt.

```{.python}
--8<-- "examples/boot/dispatch.py"
```

```bash
pip install 'fastsprout[events,tui]'
python dispatch.py submit --order-id 42
```

Look for `Receipt for order 42` before the shell prompt returns. The command
uses two local queues, so you can run it without a broker server.

## Publish from a service

Define the event with `fastsprout.core.event.Event` and inject
`events: EventPublishable = Depends()` into the service. `Messaging` supplies the publisher.
Without it, supply one in the module's `configure` function. The service
can publish an event and still return its usual response.

The [action publisher example](../learn/examples/interfaces/events/3-bus/4-action-publisher.md)
uses `pip install 'fastsprout[events,modular]'`. Calling `publish` in an action
sends the event immediately. For SQL changes, pass the publisher to
`DataR(bus=...)` instead. Data creates `CreateEvent`, `UpdateEvent`, and
`DeleteEvent` automatically and publishes them after commit. A rollback
discards pending events. Omitting `bus` disables publication, including when
constructing a SQL backend directly.

See the [events examples](../learn/examples/index.md#interfaces) for publishers,
subscriber groups, scheduling, and middleware.

## RabbitMQ

Install `fastsprout[events-rabbit]` and pass
`RabbitMQBroker(faststream.rabbit.RabbitBroker(url))` to `EventBus`. The adapter
uses the same publishing and subscription API as the in-memory broker. Pass
`route=` or `subscription=` to configure routing and native consumers.

RabbitMQ messages retain their event IDs. `EventState` tracks results from
subscribers on this adapter and exposes failures through `result.errors`.
It does not collect RPC results from other processes. Publishing waits for
the native client's acknowledgement. The default consumer acknowledges
successful handlers and rejects failed handlers. You cannot retract a published message. Call
`await adapter.stop()` to close an adapter used outside a testing context.

## Local brokers

`InMemoryBroker` is the default Bubus-backed adapter. `AsyncQueueBroker` schedules
events through `asyncio.Queue` without invoking Bubus. It accepts a queue instance
for backlog settings. Delivery starts in queue order and runs concurrently;
`await queue.join()` waits for delivery to finish. `await broker.stop()` cancels
unfinished work and stops the queue consumer.

Brokers retain the 1,000 most recently completed events by default. Pass
`history=100` for another limit, `history=0` to disable retention,
`history="session"` to retain events until the broker stops, or
`history="unlimited"` to keep them without a limit. Events being processed
remain available until they finish.

`AsyncQueueBroker(semaphore=asyncio.Semaphore(4))` limits concurrent event
deliveries. A handler that waits for another event on the same broker also
occupies a permit, so allow enough permits for nested events or omit the limit.

- [In-memory example](../learn/examples/interfaces/events/4-brokers/1-in-memory.md)
- [Async queue example](../learn/examples/interfaces/events/4-brokers/2-async-queue.md)

## NATS

Install `fastsprout[events-nats]` and use `NATSBroker` with a native
`faststream.nats.NatsBroker`. Routing and subscriptions can be configured with
`route=` and `subscription=`, as with the other transport adapters.

The default uses Core NATS, which does not persist or replay messages and
does not acknowledge persistence to publishers.
It shares EventState's local subscriber results and event IDs with the other
adapters. See the [NATS example](../learn/examples/testing/3-events/4-nats.md).

## Kafka

Install `fastsprout[events-kafka]` and pass a native
`faststream.kafka.KafkaBroker` to the `KafkaBroker` adapter. Event types select
topics, and event UUIDs serve as message keys. `group_id=` configures the
consumer group, and `subscription=` supports native consumer options.

The adapter shares EventState's local results with the other brokers.
Partition assignment, offsets, replay, and commits retain native Kafka
semantics. See the [Kafka example](../learn/examples/testing/3-events/5-kafka.md).
