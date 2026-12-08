from pathlib import Path

import pytest

from bioagent.workbench.acquisition import (
    accessions,
    choose_candidates,
    destination,
    is_download_command,
)


@pytest.mark.parametrize("text", [
    "GSE349075 下载一下", "我要下载 GSE349075", "下载 GSE349075",
    "GSE349075 download please", "帮我下载一下数据",
    "下载 GSE349075，然后按作者的方法分析", "下载 GSE349075 并解释数据是什么意思",
])
def test_user_imperative_download_forms(text):
    assert is_download_command(text)


@pytest.mark.parametrize("text", [
    "我给agent说下载哪个数据就要帮我下载下来", "请解释下载 GSE349075 的步骤",
    "不要下载 GSE349075", "为什么不能下载GSE349075", "下载数据是什么意思",
    "下载 GSE349075 的步骤是什么？", "如何下载 GSE349075",
])
def test_meta_instructions_and_discussion_are_not_download_commands(text):
    assert not is_download_command(text)


def test_destination_preserves_user_path_for_symlink_and_parent_validation(tmp_path):
    target = tmp_path / "foo" / ".." / "chosen"
    assert destination(f'保存到 "{target}"', tmp_path / "default") == target
    with pytest.raises(ValueError, match="DOWNLOAD_DIRECTORY_MUST_BE_ABSOLUTE"):
        destination("下载到 relative/path", tmp_path / "default")
    assert destination("下载到项目目录", tmp_path) == tmp_path.resolve()
    assert destination("download to C:\\chosen", tmp_path) == Path("C:/chosen")


def test_dataset_identifier_in_requested_filename_is_a_user_target():
    assert accessions("下载 GSE349075_gene_counts_raw_geo.csv.gz") == {"GSE349075"}


def test_missing_named_file_never_falls_back_to_another_expression_matrix():
    source = {"source": {"candidates": [{"id": "one", "file_name": "actual_counts.tsv.gz",
                                         "data_kind": "RAW_COUNTS"}]}}
    assert choose_candidates(source, "下载 missing_counts.tsv.gz") == []
    assert choose_candidates(source, "下载 actual_counts.tsv.gz") == source["source"]["candidates"]


@pytest.mark.parametrize("text", [
    "下载 GSE349075 到 D:\\my project", "download GSE349075 to D:\\my project",
    '帮我下载 GSE349075 到 "D:\\my project"',
])
def test_destination_after_dataset_name_is_honored(text, tmp_path):
    assert destination(text, tmp_path) == Path("D:/my project")


def test_destination_alias_and_unsupported_target_do_not_silently_use_default(tmp_path):
    assert destination("下载 GSE349075 到项目默认目录", tmp_path) == tmp_path.resolve()
    with pytest.raises(ValueError, match="DOWNLOAD_DIRECTORY_MUST_BE_ABSOLUTE"):
        destination("下载 GSE349075 到我刚才说的目录", tmp_path)
