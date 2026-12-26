# 5. Datas Overrides

<!-- example-source: examples/testing/05_contracts/05_datas_overrides.py -->

Supply domain-specific samples to the shared DataS checks.

## Source

```{.python}
--8<-- "examples/testing/05_contracts/05_datas_overrides.py"
```

## Result

```text

examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_field_lengths SKIPPED [  5%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_field_numbers SKIPPED [ 11%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_create_entity PASSED [ 17%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_get_created_entity PASSED [ 23%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_created_entity_exists PASSED [ 29%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_created_entity_is_counted PASSED [ 35%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_created_entity_is_listed PASSED [ 41%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_find_all_selected_entity PASSED [ 47%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_update_created_entity PASSED [ 52%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_patch_created_entity PASSED [ 58%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_upsert_entity PASSED [ 64%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_delete_created_entity PASSED [ 70%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_bulk_create PASSED [ 76%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_bulk_update PASSED [ 82%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_bulk_patch PASSED [ 88%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_bulk_upsert PASSED [ 94%]
examples/testing/05_contracts/05_datas_overrides.py::TestProducts::test_bulk_delete PASSED [100%]
```
