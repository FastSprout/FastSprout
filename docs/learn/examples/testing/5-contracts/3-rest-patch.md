# 3. REST Patch

<!-- example-source: examples/testing/05_contracts/03_rest_patch.py -->

The same REST contract also tests a configured PATCH schema.

## Source

```{.python}
--8<-- "examples/testing/05_contracts/03_rest_patch.py"
```

## Result

```text

examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_field_lengths SKIPPED [  3%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_field_numbers PASSED [  6%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_field_inputs PASSED [  9%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_create_entity PASSED [ 12%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_get_created_entity PASSED [ 15%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_created_entity_exists PASSED [ 18%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_created_entity_is_counted PASSED [ 21%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_created_entity_is_listed PASSED [ 25%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_find_all_selected_entity PASSED [ 28%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_update_created_entity PASSED [ 31%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_patch_created_entity PASSED [ 34%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_upsert_entity PASSED [ 37%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_delete_created_entity PASSED [ 40%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_create PASSED [ 43%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_update PASSED [ 46%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_patch PASSED [ 50%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_upsert PASSED [ 53%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_delete PASSED [ 56%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_create_rest PASSED [ 59%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_get_rest PASSED [ 62%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_get_rest_invalid_id PASSED [ 65%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_create_rest_invalid_fields PASSED [ 68%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_create_rest_valid_boundaries PASSED [ 71%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_list_rest PASSED [ 75%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_update_rest PASSED [ 78%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_patch_rest PASSED [ 81%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_delete_rest PASSED [ 84%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_create_rest PASSED [ 87%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_delete_rest PASSED [ 90%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_update_rest PASSED [ 93%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_patch_rest PASSED [ 96%]
examples/testing/05_contracts/03_rest_patch.py::TestRatings::test_bulk_upsert_rest PASSED [100%]
```
