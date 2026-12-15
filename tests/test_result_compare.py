from evaluation.result_compare import results_match


def test_numeric_tolerance_and_column_order():
    assert results_match([[4.0864206]], [[4.08642062404257]], ordered=False)
    assert results_match([[96478]], [[96478.0]], ordered=False)
    assert not results_match([[96477]], [[96478]], ordered=False)
    assert results_match([["SP", 40302]], [[40302, "SP"]], ordered=True)


def test_order_only_matters_when_gold_is_ordered():
    a, b = [["x", 1], ["y", 2]], [["y", 2], ["x", 1]]
    assert results_match(a, b, ordered=False)
    assert not results_match(a, b, ordered=True)


def test_row_count_and_case_insensitive_text():
    assert not results_match([[1], [2]], [[1]], ordered=False)
    assert results_match([["Bed_Bath_Table", 5]], [["bed_bath_table", 5]], ordered=False)
