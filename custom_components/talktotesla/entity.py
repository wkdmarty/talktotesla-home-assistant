"""Shared TalkToTesla entity helpers."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import TalkToTeslaCoordinator


class TalkToTeslaEntity(CoordinatorEntity[TalkToTeslaCoordinator]):
    """Base entity for one vehicle."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TalkToTeslaCoordinator, vin: str) -> None:
        super().__init__(coordinator)
        self.vin = vin

    @property
    def summary(self) -> dict[str, Any]:
        """Return the latest summary for this vehicle."""
        summaries = (self.coordinator.data or {}).get("summaries") or {}
        row = summaries.get(self.vin)
        return row if isinstance(row, dict) else {}

    @property
    def device_info(self) -> DeviceInfo:
        """Return the vehicle device."""
        name = str(self.summary.get("display_name") or self.vin)
        return DeviceInfo(
            identifiers={(DOMAIN, self.vin)},
            name=name,
            manufacturer="Tesla (via TalkToTesla)",
        )
