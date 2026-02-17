"""Tests for Generic Registry[T]."""
from __future__ import annotations

import pytest

from chetak_config_common.registry import Registry


# ── Test base classes ──────────────────────────────────────────────


class Animal:
    """Base class for registry tests."""

    name: str = ""


class NotAnimal:
    """Class that does not extend Animal."""


# ── Basic Registry Operations ─────────────────────────────────────


class TestRegistryBasics:
    def test_register_and_get(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        @reg.register("dog")
        class Dog(Animal):
            pass

        assert reg.get("dog") is Dog

    def test_register_sets_name_attribute(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        @reg.register("cat")
        class Cat(Animal):
            pass

        assert Cat.name == "cat"

    def test_get_unknown_raises_key_error(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        with pytest.raises(KeyError, match="Animal 'fish' not registered"):
            reg.get("fish")

    def test_key_error_lists_available(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        @reg.register("alpha")
        class Alpha(Animal):
            pass

        @reg.register("beta")
        class Beta(Animal):
            pass

        with pytest.raises(KeyError, match="alpha, beta"):
            reg.get("gamma")

    def test_empty_registry_shows_none(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        with pytest.raises(KeyError, match="\\(none\\)"):
            reg.get("anything")

    def test_list_all_returns_copy(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        @reg.register("parrot")
        class Parrot(Animal):
            pass

        result = reg.list_all()
        assert result == {"parrot": Parrot}
        # Mutating the copy should not affect the registry
        result["fake"] = Animal  # type: ignore[assignment]
        assert "fake" not in reg

    def test_len(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)
        assert len(reg) == 0

        @reg.register("a")
        class A(Animal):
            pass

        @reg.register("b")
        class B(Animal):
            pass

        assert len(reg) == 2

    def test_contains(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        @reg.register("snake")
        class Snake(Animal):
            pass

        assert "snake" in reg
        assert "lizard" not in reg


# ── Type Validation ───────────────────────────────────────────────


class TestTypeValidation:
    def test_rejects_non_subclass(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        with pytest.raises(TypeError, match="must extend Animal"):

            @reg.register("imposter")
            class Imposter(NotAnimal):  # type: ignore[type-var]
                pass

    def test_no_base_class_accepts_anything(self) -> None:
        reg: Registry = Registry("thing")

        @reg.register("x")
        class X:
            pass

        assert reg.get("x") is X


# ── Overwrite Behavior ────────────────────────────────────────────


class TestOverwrite:
    def test_overwrite_replaces_entry(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        @reg.register("wolf")
        class Wolf1(Animal):
            pass

        @reg.register("wolf")
        class Wolf2(Animal):
            pass

        assert reg.get("wolf") is Wolf2
        assert len(reg) == 1

    def test_overwrite_logs_warning(self, caplog: pytest.LogCaptureFixture) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        @reg.register("bear")
        class Bear1(Animal):
            pass

        with caplog.at_level("WARNING"):

            @reg.register("bear")
            class Bear2(Animal):
                pass

        assert "Overwriting" in caplog.text
        assert "bear" in caplog.text


# ── Multiple Registries ───────────────────────────────────────────


class TestMultipleRegistries:
    def test_registries_are_independent(self) -> None:
        reg1: Registry[Animal] = Registry("animals1", base_class=Animal)
        reg2: Registry[Animal] = Registry("animals2", base_class=Animal)

        @reg1.register("fox")
        class Fox1(Animal):
            pass

        @reg2.register("fox")
        class Fox2(Animal):
            pass

        assert reg1.get("fox") is Fox1
        assert reg2.get("fox") is Fox2


# ── Repr ──────────────────────────────────────────────────────────


class TestRepr:
    def test_repr_format(self) -> None:
        reg: Registry[Animal] = Registry("animal", base_class=Animal)

        @reg.register("zebra")
        class Zebra(Animal):
            pass

        r = repr(reg)
        assert "Registry[animal]" in r
        assert "entries=1" in r
        assert "zebra" in r
