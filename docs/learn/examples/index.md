# Examples

Find an example by layer. Each page shows the code and its recorded output.

## Core

- **1. Typed Object**
  - [1. Typed Dataclass](core/1-typed-object/1-typed-dataclass.md)
  - [2. Typed Pydantic Dataclass](core/1-typed-object/2-typed-pydantic-dataclass.md)
  - [3. Base Schema](core/1-typed-object/3-base-schema.md)
- **2. Fields**
  - [1. Field Ref ORM](core/2-fields/1-field-ref-orm.md)
  - [2. Field Assignment](core/2-fields/2-field-assignment.md)
- **3. Action**
  - [1. Base Action](core/3-action/1-base-action.md)
  - [2. Action Sequence](core/3-action/2-action-sequence.md)
  - [3. Action Iterable](core/3-action/3-action-iterable.md)
  - [3. Action Iterator](core/3-action/3-action-iterator.md)
- **4. DTO**
  - [1. Visibility](core/4-dto/1-visibility.md)
  - [2. SQL](core/4-dto/2-sql.md)
  - [3. Extra Fields](core/4-dto/3-extra-fields.md)

## Actions

- **1. Action**
  - **1. Class**
    - [1. Pydantic](actions/1-action/1-class/1-pydantic.md)
    - [2. Dataclass](actions/1-action/1-class/2-dataclass.md)
    - [3. Object](actions/1-action/1-class/3-object.md)
  - **2. Class With Depends**
    - [1. Pydantic](actions/1-action/2-class-with-depends/1-pydantic.md)
    - [2. Dataclass](actions/1-action/2-class-with-depends/2-dataclass.md)
    - [3. Object](actions/1-action/2-class-with-depends/3-object.md)
    - [4. Dependencies](actions/1-action/2-class-with-depends/4-dependencies.md)
  - **3. Function**
    - [1. Pydantic](actions/1-action/3-function/1-pydantic.md)
    - [2. Dataclass](actions/1-action/3-function/2-dataclass.md)
    - [3. Object](actions/1-action/3-function/3-object.md)
  - **4. Function With Depends**
    - [1. Pydantic](actions/1-action/4-function-with-depends/1-pydantic.md)
    - [2. Dataclass](actions/1-action/4-function-with-depends/2-dataclass.md)
    - [3. Object](actions/1-action/4-function-with-depends/3-object.md)
    - [4. Dependencies](actions/1-action/4-function-with-depends/4-dependencies.md)
- **2. Action Group**
  - **1. Service**
    - **1. Class**
      - [1. Standard](actions/2-action-group/1-service/1-class/1-standard.md)
      - [2. Composite](actions/2-action-group/1-service/1-class/2-composite.md)
      - [4. Composite Classes](actions/2-action-group/1-service/1-class/4-composite-classes.md)
    - [1. Composite Mix](actions/2-action-group/1-service/1-composite-mix.md)
    - **2. Decorator**
      - [1. Standard](actions/2-action-group/1-service/2-decorator/1-standard.md)
      - [2. Composite](actions/2-action-group/1-service/2-decorator/2-composite.md)
      - [3. Composite Classes](actions/2-action-group/1-service/2-decorator/3-composite-classes.md)
      - [4. Static Method](actions/2-action-group/1-service/2-decorator/4-static-method.md)
    - [3. Dependencies](actions/2-action-group/1-service/3-dependencies.md)
  - **2. CRUD Service**
    - [1. Standard](actions/2-action-group/2-crud-service/1-standard.md)
    - [2. Standard DTO](actions/2-action-group/2-crud-service/2-standard-dto.md)
    - [3. Update And Patch](actions/2-action-group/2-crud-service/3-update-and-patch.md)
    - [4. Custom Write Schemas](actions/2-action-group/2-crud-service/4-custom-write-schemas.md)
    - [5. Schema States](actions/2-action-group/2-crud-service/5-schema-states.md)
    - [6. Bulk Operations](actions/2-action-group/2-crud-service/6-bulk-operations.md)
    - [7. Bulk Dependencies](actions/2-action-group/2-crud-service/7-bulk-dependencies.md)
    - [8. Chunk Replacement](actions/2-action-group/2-crud-service/8-chunk-replacement.md)
    - [9. Query Reads](actions/2-action-group/2-crud-service/9-query-reads.md)
    - [10. Query Writes](actions/2-action-group/2-crud-service/10-query-writes.md)
    - [11. Upserts](actions/2-action-group/2-crud-service/11-upserts.md)
    - [12. Joins](actions/2-action-group/2-crud-service/12-joins.md)
    - [13. Mapping](actions/2-action-group/2-crud-service/13-mapping.md)
    - [14. Nested Entities](actions/2-action-group/2-crud-service/14-nested-entities.md)
    - [15. Query Pagination](actions/2-action-group/2-crud-service/15-query-pagination.md)
    - [16. Reusable Query](actions/2-action-group/2-crud-service/16-reusable-query.md)
    - [17. Operation Controls](actions/2-action-group/2-crud-service/17-operation-controls.md)
    - [18. Explicit Dtos](actions/2-action-group/2-crud-service/18-explicit-dtos.md)
    - [19. Exists](actions/2-action-group/2-crud-service/19-exists.md)
    - [20. Validation](actions/2-action-group/2-crud-service/20-validation.md)
    - [21. Operation Dependencies](actions/2-action-group/2-crud-service/21-operation-dependencies.md)
    - [22. Singleton Dependencies](actions/2-action-group/2-crud-service/22-singleton-dependencies.md)
    - [23. Cursor Pagination](actions/2-action-group/2-crud-service/23-cursor-pagination.md)
    - [24. Composite Service](actions/2-action-group/2-crud-service/24-composite-service.md)
    - [25. Singleton Composite Service](actions/2-action-group/2-crud-service/25-singleton-composite-service.md)
    - [26. Field Predicate Writes](actions/2-action-group/2-crud-service/26-field-predicate-writes.md)
- **3. Context**
  - [1. Dependency](actions/3-context/1-dependency.md)
  - [2. Injection](actions/3-context/2-injection.md)
  - [3. Custom Vars](actions/3-context/3-custom-vars.md)
  - [4. Dependency Chain](actions/3-context/4-dependency-chain.md)
- **4. Workflow**
  - **1. Linear**
    - [1. Function](actions/4-workflow/1-linear/1-function.md)
  - **2. Graph**
    - [1. Function](actions/4-workflow/2-graph/1-function.md)
  - **3. Branch**
    - [1. Function](actions/4-workflow/3-branch/1-function.md)
  - **4. State**
    - [1. Pydantic](actions/4-workflow/4-state/1-pydantic.md)
  - **5. Services**
    - [1. Service](actions/4-workflow/5-services/1-service.md)
  - **6. Nested**
    - [1. Workflow](actions/4-workflow/6-nested/1-workflow.md)
  - **7. Nullable**
    - [1. Function](actions/4-workflow/7-nullable/1-function.md)
    - [2. Class](actions/4-workflow/7-nullable/2-class.md)
  - **8. Sequence**
    - [1. Function](actions/4-workflow/8-sequence/1-function.md)
    - [2. Class](actions/4-workflow/8-sequence/2-class.md)
  - **9. Iterable**
    - [1. Function](actions/4-workflow/9-iterable/1-function.md)
    - [2. Class](actions/4-workflow/9-iterable/2-class.md)
  - **10. Iterator**
    - [1. Function](actions/4-workflow/10-iterator/1-function.md)
    - [2. Class](actions/4-workflow/10-iterator/2-class.md)

## Data

- **1. DataR**
  - [1. Smart Router](data/1-datar/1-smart-router.md)
  - [2. Events Subscriber](data/1-datar/2-events-subscriber.md)
  - [3. Dependencies](data/1-datar/3-dependencies.md)
- **2. Stream**
  - [1. Joined Stream](data/2-stream/1-joined-stream.md)
  - [2. Routed Join](data/2-stream/2-routed-join.md)
  - [3. Nested Joins](data/2-stream/3-nested-joins.md)
  - [4. Query Conditions](data/2-stream/4-query-conditions.md)
  - [5. Query Joins](data/2-stream/5-query-joins.md)
  - [6. Sqlalchemy Query](data/2-stream/6-sqlalchemy-query.md)
  - [7. Mixed Join Stages](data/2-stream/7-mixed-join-stages.md)

## Events

- **1. Decorators**
  - [1. Pub Pusher](events/1-decorators/1-pub-pusher.md)
  - [2. Sub Handler](events/1-decorators/2-sub-handler.md)
  - [3. Pub Sub Handler](events/1-decorators/3-pub-sub-handler.md)
- **2. Advance Decorators**
  - **1. Events Group**
    - [1. As Completed](events/2-advance-decorators/1-events-group/1-as-completed.md)
    - [2. Simple List](events/2-advance-decorators/1-events-group/2-simple-list.md)
    - [3. Event Group In Bus](events/2-advance-decorators/1-events-group/3-event-group-in-bus.md)
  - [1. Schedule Event](events/2-advance-decorators/1-schedule-event.md)
- **3. Bus**
  - [1. Middleware](events/3-bus/1-middleware.md)
  - [2. Custom Event Bus](events/3-bus/2-custom-event-bus.md)
  - [3. Result Schema](events/3-bus/3-result-schema.md)
- **4. Brokers**
  - [1. In Memory](events/4-brokers/1-in-memory.md)
  - [2. Async Queue](events/4-brokers/2-async-queue.md)

## Interfaces

- **REST**
  - **1. Decorators**
    - [1. Action](interfaces/rest/1-decorators/1-action.md)
    - [2. Service](interfaces/rest/1-decorators/2-service.md)
    - [3. Facade](interfaces/rest/1-decorators/3-facade.md)
    - [4. Selected Methods](interfaces/rest/1-decorators/4-selected-methods.md)
  - **2. Routing**
    - [1. Nested Routes](interfaces/rest/2-routing/1-nested-routes.md)
    - [2. Path Parameter](interfaces/rest/2-routing/2-path-parameter.md)
  - **3. Requests**
    - [1. Validate Request](interfaces/rest/3-requests/1-validate-request.md)
    - [2. Query](interfaces/rest/3-requests/2-query.md)
    - [3. Form](interfaces/rest/3-requests/3-form.md)
    - [4. Upload](interfaces/rest/3-requests/4-upload.md)
  - **4. Responses**
    - [1. Response Types](interfaces/rest/4-responses/1-response-types.md)
    - [2. Custom Response](interfaces/rest/4-responses/2-custom-response.md)
  - **5. Dependencies**
    - [1. Errors And Dependencies](interfaces/rest/5-dependencies/1-errors-and-dependencies.md)
    - [2. Request Check](interfaces/rest/5-dependencies/2-request-check.md)
    - [3. Service Dependency](interfaces/rest/5-dependencies/3-service-dependency.md)
    - [4. Request Settings](interfaces/rest/5-dependencies/4-request-settings.md)
    - [5. Service Field](interfaces/rest/5-dependencies/5-service-field.md)
    - [6. Class Dependency](interfaces/rest/5-dependencies/6-class-dependency.md)
    - [7. Middleware](interfaces/rest/5-dependencies/7-middleware.md)
    - [8. Service Factory](interfaces/rest/5-dependencies/8-service-factory.md)
    - [9. Route Settings](interfaces/rest/5-dependencies/9-route-settings.md)
  - **6. CRUD**
    - [1. CRUD](interfaces/rest/6-crud/1-crud.md)
    - [2. CRUD Join](interfaces/rest/6-crud/2-crud-join.md)
    - [3. Custom CRUD](interfaces/rest/6-crud/3-custom-crud.md)
    - [4. Pagination](interfaces/rest/6-crud/4-pagination.md)
    - [5. Custom Action](interfaces/rest/6-crud/5-custom-action.md)
    - [6. Bulk Create](interfaces/rest/6-crud/6-bulk-create.md)
    - [7. Create Schema](interfaces/rest/6-crud/7-create-schema.md)
    - [8. Update Schema](interfaces/rest/6-crud/8-update-schema.md)
    - [9. Read Schema](interfaces/rest/6-crud/9-read-schema.md)
    - [10. Selected Operations](interfaces/rest/6-crud/10-selected-operations.md)
  - **7. Streaming**
    - [1. Stream](interfaces/rest/7-streaming/1-stream.md)
    - [2. Server Sent Events](interfaces/rest/7-streaming/2-server-sent-events.md)
    - [3. Raw Stream](interfaces/rest/7-streaming/3-raw-stream.md)
    - [4. Yield Dependency](interfaces/rest/7-streaming/4-yield-dependency.md)
  - **8. Websocket**
    - [1. Websocket](interfaces/rest/8-websocket/1-websocket.md)
  - **9. Application**
    - [1. Native Router](interfaces/rest/9-application/1-native-router.md)
    - [2. Cors](interfaces/rest/9-application/2-cors.md)
    - [3. Exception Handler](interfaces/rest/9-application/3-exception-handler.md)
    - [4. Background Task](interfaces/rest/9-application/4-background-task.md)
    - [5. Multiple Modules](interfaces/rest/9-application/5-multiple-modules.md)
  - **10. Security**
    - [1. Bearer](interfaces/rest/10-security/1-bearer.md)
    - [2. Security Settings](interfaces/rest/10-security/2-security-settings.md)
    - [3. Module Dependency](interfaces/rest/10-security/3-module-dependency.md)
    - [4. Callable Dependency](interfaces/rest/10-security/4-callable-dependency.md)
    - [5. Core Dependency](interfaces/rest/10-security/5-core-dependency.md)
    - [6. Security Context](interfaces/rest/10-security/6-security-context.md)

## Testing

- **1. Core**
  - [1. Function Steps](testing/1-core/1-function-steps.md)
  - [2. Method Steps](testing/1-core/2-method-steps.md)
  - [3. Properties](testing/1-core/3-properties.md)
- **2. Data**
  - [1. SQLite](testing/2-data/1-sqlite.md)
  - [2. PostgreSQL](testing/2-data/2-postgresql.md)
  - [3. MySQL](testing/2-data/3-mysql.md)
  - [4. Oracle](testing/2-data/4-oracle.md)
- **3. Events**
  - [1. RabbitMQ](testing/3-events/1-rabbitmq.md)
  - [2. In Memory](testing/3-events/2-in-memory.md)
  - [3. Async Queue](testing/3-events/3-async-queue.md)
  - [4. NATS](testing/3-events/4-nats.md)
  - [5. Kafka](testing/3-events/5-kafka.md)
- **4. Interfaces**
  - [1. REST](testing/4-interfaces/1-rest.md)

## Modular and Boot

- [Run two modules with Boot](modular/index.md)
