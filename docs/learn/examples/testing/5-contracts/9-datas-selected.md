# 9. Datas Selected

<!-- example-source: examples/testing/05_contracts/09_datas_selected.py -->

Test a data service with only selected operations enabled.

## Source

```{.python}
--8<-- "examples/testing/05_contracts/09_datas_selected.py"
```

## Result

```text

examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_field_lengths PASSED [  5%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_field_numbers PASSED [ 11%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_create_entity SKIPPED [ 17%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_get_created_entity PASSED [ 23%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_created_entity_exists SKIPPED [ 29%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_created_entity_is_counted SKIPPED [ 35%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_created_entity_is_listed SKIPPED [ 41%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_find_all_selected_entity PASSED [ 47%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_update_created_entity PASSED [ 52%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_patch_created_entity SKIPPED [ 58%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_upsert_entity SKIPPED [ 64%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_delete_created_entity SKIPPED [ 70%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_bulk_create SKIPPED [ 76%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_bulk_update SKIPPED [ 82%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_bulk_patch SKIPPED [ 88%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_bulk_upsert SKIPPED [ 94%]
examples/testing/05_contracts/09_datas_selected.py::TestArticles::test_bulk_delete SKIPPED [100%]
```
