"""Lock entities for a TalkToTesla vehicle, including PIN prompts."""

from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .commands import async_send_command, raise_for_closure_result
from .const import DOMAIN, PIN_CODE_FORMAT
from .coordinator import TalkToTeslaCoordinator
from .entity import TalkToTeslaEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the car lock and the PIN keypad entities, keeping their registry entries."""
    coordinator: TalkToTeslaCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    tracked: set[str] = set()

    @callback
    def _sync_entities() -> None:
        to_add: list[LockEntity] = []
        for item in coordinator.data.get("vehicles") or []:
            vin = str(item.get("vin") or "")
            if not vin:
                continue
            for entity in _entities_for_vehicle(coordinator, vin):
                unique_id = str(entity.unique_id)
                if unique_id in tracked:
                    continue
                tracked.add(unique_id)
                to_add.append(entity)
        if to_add:
            async_add_entities(to_add)

    _sync_entities()
    entry.async_on_unload(coordinator.async_add_listener(_sync_entities))


def _entities_for_vehicle(
    coordinator: TalkToTeslaCoordinator, vin: str
) -> list[LockEntity]:
    entities: list[LockEntity] = [TalkToTeslaLock(coordinator, vin)]
    entities.append(TalkToTeslaPinActionLock(coordinator, vin, "unlock"))
    entities.append(TalkToTeslaPinActionLock(coordinator, vin, "lock"))
    entities.append(TalkToTeslaClosureLock(coordinator, vin, "trunk"))
    entities.append(TalkToTeslaClosureLock(coordinator, vin, "frunk"))
    entities.append(TalkToTeslaPinPairLock(coordinator, vin, "climate"))
    entities.append(TalkToTeslaPinPairLock(coordinator, vin, "charge"))
    entities.append(TalkToTeslaPinActionLock(coordinator, vin, "fart"))
    known_services = {
        "lock",
        "unlock",
        "trunk",
        "frunk",
        "climate_start",
        "climate_stop",
        "charge_start",
        "charge_stop",
        "fart",
    }
    for service in coordinator.pin_required_services():
        if service in known_services or service in {
            "trunk_open",
            "trunk_close",
            "frunk_open",
            "frunk_close",
        }:
            continue
        entities.append(TalkToTeslaGenericPinLock(coordinator, vin, service))
    return entities


class TalkToTeslaLock(TalkToTeslaEntity, LockEntity):
    """Door lock for one vehicle."""

    _attr_translation_key = "lock"

    def __init__(self, coordinator: TalkToTeslaCoordinator, vin: str) -> None:
        super().__init__(coordinator, vin)
        self._attr_unique_id = f"{vin}_lock"

    @property
    def code_format(self) -> str | None:
        """Ask for a code only when the PIN map is known and both directions need it."""
        if not self.coordinator.pin_settings_known:
            return None
        if self.coordinator.pin_required("lock") and self.coordinator.pin_required("unlock"):
            return PIN_CODE_FORMAT
        return None

    @property
    def is_locked(self) -> bool | None:
        """Return True if locked, False if unlocked, or None if unknown."""
        state = self.summary.get("vehicle_state")
        if isinstance(state, dict) and "locked" in state:
            return bool(state.get("locked"))
        return None

    async def async_lock(self, **kwargs: Any) -> None:
        """Lock the vehicle."""
        await self._async_command("lock", kwargs.get("code"))

    async def async_unlock(self, **kwargs: Any) -> None:
        """Unlock the vehicle."""
        try:
            await self._async_command("unlock", kwargs.get("code"))
        except HomeAssistantError as err:
            if (
                not self.coordinator.pin_settings_known
                and str(err) == "Enter the TalkToTesla PIN for this command"
            ):
                raise HomeAssistantError(
                    "Enter the TalkToTesla PIN on the Unlock doors PIN keypad entity"
                ) from err
            raise

    async def _async_command(self, action: str, code: Any) -> None:
        await async_send_command(
            self.coordinator,
            self.vin,
            action,
            pin=str(code) if code else None,
            label=action,
        )
        await self.coordinator.async_request_refresh()


class TalkToTeslaPinActionLock(TalkToTeslaEntity, LockEntity):
    """One PIN-gated action. The standard lock card shows the keypad."""

    def __init__(self, coordinator: TalkToTeslaCoordinator, vin: str, action: str) -> None:
        super().__init__(coordinator, vin)
        self._action = action
        self._attr_translation_key = f"{action}_pin"
        self._attr_unique_id = f"{vin}_{action}_pin"

    @property
    def available(self) -> bool:
        """Stay available when the PIN map is unknown, or while this action still needs a PIN."""
        return super().available and self._still_required()

    def _still_required(self) -> bool:
        if not self.coordinator.pin_settings_known:
            return True
        if self._action == "unlock":
            return self.coordinator.pin_required("unlock") and not self.coordinator.pin_required(
                "lock"
            )
        if self._action == "lock":
            return self.coordinator.pin_required("lock") and not self.coordinator.pin_required(
                "unlock"
            )
        return self.coordinator.pin_required(self._action)

    @property
    def code_format(self) -> str | None:
        """Prompt when the PIN map is unknown, or while this action needs a PIN."""
        return PIN_CODE_FORMAT if self._still_required() else None

    @property
    def is_locked(self) -> bool | None:
        """Mirror the car lock, or stay locked for a one-shot command."""
        if self._action == "fart":
            return True
        state = self.summary.get("vehicle_state")
        if isinstance(state, dict) and "locked" in state:
            return bool(state.get("locked"))
        return None

    async def async_unlock(self, **kwargs: Any) -> None:
        """Run the PIN-gated action."""
        if self._action == "lock":
            raise HomeAssistantError("Use Doors to lock the car")
        await async_send_command(
            self.coordinator,
            self.vin,
            self._action,
            pin=str(kwargs.get("code") or "") or None,
            label=self._action,
        )
        if self._action != "fart":
            await self.coordinator.async_request_refresh()

    async def async_lock(self, **kwargs: Any) -> None:
        """Lock from the PIN entity when that is the gated action."""
        if self._action == "unlock":
            raise HomeAssistantError("Use Doors to lock the car")
        if self._action != "lock":
            raise HomeAssistantError("This control only sends the PIN-protected command")
        await async_send_command(
            self.coordinator,
            self.vin,
            "lock",
            pin=str(kwargs.get("code") or "") or None,
            label="lock",
        )
        await self.coordinator.async_request_refresh()


class TalkToTeslaClosureLock(TalkToTeslaEntity, LockEntity):
    """Boot or frunk control that asks for the PIN in the lock keypad."""

    def __init__(self, coordinator: TalkToTeslaCoordinator, vin: str, closure: str) -> None:
        super().__init__(coordinator, vin)
        self._closure = closure
        self._label = "boot" if closure == "trunk" else "frunk"
        self._state_key = "rt" if closure == "trunk" else "ft"
        self._attr_translation_key = f"{self._label}_pin"
        self._attr_unique_id = f"{vin}_{closure}_pin"

    def _needed(self) -> bool:
        return (
            not self.coordinator.pin_settings_known
            or self.coordinator.pin_required(self._closure)
        )

    @property
    def available(self) -> bool:
        """Stay available when the PIN map is unknown, or while the lid needs a PIN."""
        return super().available and self._needed()

    @property
    def code_format(self) -> str | None:
        """Prompt when the PIN map is unknown, or while the lid needs a PIN."""
        return PIN_CODE_FORMAT if self._needed() else None

    @property
    def is_locked(self) -> bool | None:
        """Locked means the lid is closed."""
        vehicle_state = self.summary.get("vehicle_state")
        if not isinstance(vehicle_state, dict) or self._state_key not in vehicle_state:
            return None
        value = vehicle_state.get(self._state_key)
        if value is None:
            return None
        try:
            return int(value) == 0
        except (TypeError, ValueError):
            return None

    async def async_unlock(self, **kwargs: Any) -> None:
        """Open the boot or frunk through the guarded backend command."""
        action = "trunk_open" if self._closure == "trunk" else "frunk_open"
        payload = await async_send_command(
            self.coordinator,
            self.vin,
            action,
            pin=str(kwargs.get("code") or "") or None,
            label=f"open the {self._label}",
        )
        raise_for_closure_result(payload, label=self._label, verb="open")
        await self.coordinator.async_refresh_vehicle(self.vin)

    async def async_lock(self, **kwargs: Any) -> None:
        """Close the boot. The frunk cannot be closed remotely."""
        if self._closure != "trunk":
            raise HomeAssistantError("The frunk cannot be closed remotely")
        payload = await async_send_command(
            self.coordinator,
            self.vin,
            "trunk_close",
            pin=str(kwargs.get("code") or "") or None,
            label="close the boot",
        )
        raise_for_closure_result(payload, label=self._label, verb="close")
        await self.coordinator.async_refresh_vehicle(self.vin)


class TalkToTeslaGenericPinLock(TalkToTeslaEntity, LockEntity):
    """Keypad for a PIN-required service that has no dedicated control."""

    def __init__(self, coordinator: TalkToTeslaCoordinator, vin: str, service: str) -> None:
        super().__init__(coordinator, vin)
        self._service = service
        self._attr_name = f"{service.replace('_', ' ')} PIN"
        self._attr_unique_id = f"{vin}_{service}_pin"

    def _needed(self) -> bool:
        return (
            not self.coordinator.pin_settings_known
            or self.coordinator.pin_required(self._service)
        )

    @property
    def code_format(self) -> str | None:
        """Prompt when the PIN map is unknown, or while this service needs a PIN."""
        return PIN_CODE_FORMAT if self._needed() else None

    @property
    def available(self) -> bool:
        """Stay available when the PIN map is unknown, or while this service needs a PIN."""
        return super().available and self._needed()

    @property
    def is_locked(self) -> bool | None:
        """One-shot services stay locked."""
        return True

    async def async_unlock(self, **kwargs: Any) -> None:
        """Send the PIN-required service."""
        await async_send_command(
            self.coordinator,
            self.vin,
            self._service,
            pin=str(kwargs.get("code") or "") or None,
            label=self._service.replace("_", " "),
        )

    async def async_lock(self, **kwargs: Any) -> None:
        """This control only sends the PIN-protected service."""
        _ = kwargs
        raise HomeAssistantError("This control only sends the PIN-protected command")


class TalkToTeslaPinPairLock(TalkToTeslaEntity, LockEntity):
    """Climate or charge control that prompts when either direction needs a PIN."""

    def __init__(self, coordinator: TalkToTeslaCoordinator, vin: str, kind: str) -> None:
        super().__init__(coordinator, vin)
        self._kind = kind
        self._on_action = "climate_start" if kind == "climate" else "charge_start"
        self._off_action = "climate_stop" if kind == "climate" else "charge_stop"
        self._attr_translation_key = f"{kind}_pin"
        self._attr_unique_id = f"{vin}_{kind}_pin"

    @property
    def available(self) -> bool:
        """Stay available when the PIN map is unknown, or while either direction needs a PIN."""
        return super().available and self._needed()

    def _needed(self) -> bool:
        if not self.coordinator.pin_settings_known:
            return True
        return self.coordinator.pin_required(self._on_action) or self.coordinator.pin_required(
            self._off_action
        )

    @property
    def code_format(self) -> str | None:
        """Prompt when the PIN map is unknown, or while either direction needs a PIN."""
        return PIN_CODE_FORMAT if self._needed() else None

    @property
    def is_locked(self) -> bool | None:
        """Locked means climate is off or the car is not charging."""
        if self._kind == "climate":
            climate = self.summary.get("climate_state")
            if isinstance(climate, dict) and "is_climate_on" in climate:
                return not bool(climate.get("is_climate_on"))
            return None
        charge = self.summary.get("charge_state")
        if isinstance(charge, dict) and charge.get("charging_state"):
            return str(charge.get("charging_state")) != "Charging"
        return None

    async def async_unlock(self, **kwargs: Any) -> None:
        """Start climate or charging."""
        code = str(kwargs.get("code") or "") or None
        if self.coordinator.pin_settings_known and not self.coordinator.pin_required(
            self._on_action
        ):
            code = None
        await async_send_command(
            self.coordinator,
            self.vin,
            self._on_action,
            pin=code,
            label=self._on_action.replace("_", " "),
        )
        await self.coordinator.async_request_refresh()

    async def async_lock(self, **kwargs: Any) -> None:
        """Stop climate or charging."""
        code = str(kwargs.get("code") or "") or None
        if self.coordinator.pin_settings_known and not self.coordinator.pin_required(
            self._off_action
        ):
            code = None
        await async_send_command(
            self.coordinator,
            self.vin,
            self._off_action,
            pin=code,
            label=self._off_action.replace("_", " "),
        )
        await self.coordinator.async_request_refresh()
