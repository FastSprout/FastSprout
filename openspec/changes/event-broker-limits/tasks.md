## 1. Broker behavior

- [x] 1.1 Limit completed event history by default and support configured retention modes.
- [x] 1.2 Allow an optional semaphore on the local queue broker and release it during shutdown.
- [x] 1.3 Route inherited transport events once using the most specific locally registered type.
- [x] 1.4 Test retention, cancellation, optional concurrency, and transport route ordering; document broker configuration.
- [x] 1.5 Verify inherited-event delivery against real Kafka, NATS, and RabbitMQ services on Python 3.12–3.14.
