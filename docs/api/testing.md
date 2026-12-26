# Testing API

## Service contracts

::: fastsprout.testing.actions.service.BaseTestService

::: fastsprout.testing.actions.datas.BaseTestDataS

::: fastsprout.testing.interfaces.datas.BaseTestRestDataS

::: fastsprout.testing.core
    options:
      show_root_heading: false
      show_root_toc_entry: false

## Databases

::: fastsprout.testing.data.sql.TestSQLDatabase

::: fastsprout.testing.data.sqlite.sqlite
    options:
      heading: TestSQLite

::: fastsprout.testing.data.postgresql.postgresql
    options:
      heading: TestPostgreSQL

::: fastsprout.testing.data.mysql.mysql
    options:
      heading: TestMySQL

::: fastsprout.testing.data.mariadb.mariadb
    options:
      heading: TestMariaDB

::: fastsprout.testing.data.oracle.oracle
    options:
      heading: TestOracle

## Brokers

::: fastsprout.testing.events.rabbitmq.rabbitmq
    options:
      heading: TestRabbitMQ

::: fastsprout.testing.events.nats.nats
    options:
      heading: TestNATS

::: fastsprout.testing.events.kafka.kafka
    options:
      heading: TestKafka

## Interfaces

Import `TestRest` from `fastsprout.testing.interfaces`.

::: fastsprout.testing.interfaces.rest.rest_client
    options:
      heading: TestRest
