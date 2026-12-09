"""Schema card is registered as dashboard resource."""

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.solvis import _async_register_card


async def test_card_resource(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "lovelace", {})
    resources = hass.data["lovelace"].resources
    await _async_register_card(hass, "/solvis_static/solvis-schema-card.js?v=1")
    await _async_register_card(hass, "/solvis_static/solvis-schema-card.js?v=1")
    await _async_register_card(hass, "/solvis_static/solvis-schema-card.js?v=2")
    items = resources.async_items()
    assert [(i["url"], i["type"]) for i in items] == [("/solvis_static/solvis-schema-card.js?v=2", "module")]
