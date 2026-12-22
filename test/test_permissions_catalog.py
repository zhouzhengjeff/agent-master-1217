"""权限目录常量测试（Task 1）

验证 PERMISSION_CATALOG 56 条、无通配码、code 唯一、模块前缀集合等约束。
"""

import pytest

from src.modules.rbac.model import (
    ALL_PERMISSION_CODES,
    PERMISSION_CATALOG,
    PERMISSION_MODULES,
)


def test_catalog_has_exactly_56_codes():
    """总条数：56 条"""
    assert len(PERMISSION_CATALOG) == 56
    assert len(ALL_PERMISSION_CODES) == 56  # 无重复 code


def test_catalog_contains_no_wildcard_codes():
    """禁止通配符 '*'"""
    assert not any("*" in code for code, _, _ in PERMISSION_CATALOG)


def test_catalog_modules_match_spec():
    """模块前缀集合 = {agent, model, provider, prompt, knowledge, tool, system}"""
    assert PERMISSION_MODULES == {
        "agent",
        "model",
        "provider",
        "prompt",
        "knowledge",
        "tool",
        "system",
    }


def test_catalog_contains_the_eight_agent_codes():
    """Agent 模块 8 条：read/create/update/delete/run/publish/version/rollback"""
    expected = {
        "agent:read",
        "agent:create",
        "agent:update",
        "agent:delete",
        "agent:run",
        "agent:publish",
        "agent:version",
        "agent:rollback",
    }
    assert expected <= ALL_PERMISSION_CODES


def test_catalog_contains_knowledge_document_codes():
    """Knowledge 文档相关：upload/read/delete/retry / segment 读/改/删 / retrieval-test / config"""
    expected = {
        "knowledge:document:upload",
        "knowledge:document:read",
        "knowledge:document:delete",
        "knowledge:document:retry",
        "knowledge:segment:read",
        "knowledge:segment:update",
        "knowledge:segment:delete",
        "knowledge:retrieval-test",
        "knowledge:config",
    }
    assert expected <= ALL_PERMISSION_CODES


def test_catalog_system_permission_codes():
    """System 权限：四大类 user/role/permission 增删改查 + assign-role/assign-permission"""
    expected = {
        "system:user:list",
        "system:user:create",
        "system:user:update",
        "system:user:delete",
        "system:user:assign-role",
        "system:role:list",
        "system:role:create",
        "system:role:update",
        "system:role:delete",
        "system:role:assign-permission",
        "system:permission:list",
        "system:permission:create",
        "system:permission:update",
        "system:permission:delete",
    }
    assert expected <= ALL_PERMISSION_CODES