"""Tests for RBAC — role-permission matrix and guards."""
from __future__ import annotations

import pytest

from src.core.rbac import Permission, get_permissions, has_permission


class TestRolePermissions:
    def test_admin_has_all_permissions(self):
        """Admin role should have every defined permission."""
        perms = get_permissions("admin")
        for p in Permission:
            assert p in perms, f"Admin missing {p.value}"

    def test_trader_can_place_orders(self):
        assert has_permission("trader", Permission.ORDER_PLACE)
        assert has_permission("trader", Permission.ORDER_CANCEL)

    def test_trader_cannot_manage_kill_switch(self):
        assert not has_permission("trader", Permission.KILL_SWITCH_MANAGE)

    def test_trader_cannot_delete_strategy(self):
        assert not has_permission("trader", Permission.STRATEGY_DELETE)

    def test_trader_cannot_deploy_strategy(self):
        assert not has_permission("trader", Permission.STRATEGY_DEPLOY)

    def test_viewer_read_only(self):
        assert has_permission("viewer", Permission.STRATEGY_READ)
        assert has_permission("viewer", Permission.ORDER_READ)
        assert has_permission("viewer", Permission.ANALYTICS_READ)

    def test_viewer_cannot_write(self):
        assert not has_permission("viewer", Permission.ORDER_PLACE)
        assert not has_permission("viewer", Permission.STRATEGY_CREATE)
        assert not has_permission("viewer", Permission.JOURNAL_WRITE)

    def test_system_role_limited(self):
        assert has_permission("system", Permission.ORDER_READ)
        assert has_permission("system", Permission.SYSTEM_READ)
        assert not has_permission("system", Permission.ORDER_PLACE)
        assert not has_permission("system", Permission.STRATEGY_CREATE)

    def test_unknown_role_has_no_permissions(self):
        perms = get_permissions("hacker")
        assert len(perms) == 0

    def test_viewer_can_read_journal(self):
        assert has_permission("viewer", Permission.JOURNAL_READ)

    def test_trader_can_write_journal(self):
        assert has_permission("trader", Permission.JOURNAL_WRITE)

    def test_admin_can_manage_users(self):
        assert has_permission("admin", Permission.USER_MANAGE)

    def test_trader_cannot_manage_users(self):
        assert not has_permission("trader", Permission.USER_MANAGE)

    def test_permission_is_string_enum(self):
        assert Permission.ORDER_PLACE.value == "order:place"
        assert isinstance(Permission.ORDER_PLACE, str)
