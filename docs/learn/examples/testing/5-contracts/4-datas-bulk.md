# 4. Datas Bulk

<!-- example-source: examples/testing/05_contracts/04_datas_bulk.py -->

Override synthetic batch data in the shared DataS checks.

## Source

```{.python}
--8<-- "examples/testing/05_contracts/04_datas_bulk.py"
```

## Result

```text

examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_field_lengths SKIPPED [  5%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_field_numbers SKIPPED [ 11%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_field_inputs PASSED [ 16%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_create_entity PASSED [ 22%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_get_created_entity PASSED [ 27%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_created_entity_exists PASSED [ 33%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_created_entity_is_counted PASSED [ 38%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_created_entity_is_listed PASSED [ 44%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_find_all_selected_entity PASSED [ 50%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_update_created_entity PASSED [ 55%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_patch_created_entity PASSED [ 61%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_upsert_entity PASSED [ 66%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_delete_created_entity PASSED [ 72%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_bulk_create PASSED [ 77%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_bulk_update PASSED [ 83%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_bulk_patch PASSED [ 88%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_bulk_upsert PASSED [ 94%]
examples/testing/05_contracts/04_datas_bulk.py::TestAlbums::test_bulk_delete PASSED [100%]
```
