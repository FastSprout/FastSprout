"""Pass a nested address and a mapping as JSON.

A missing address keeps the default depot. Pass `--address null` for pickup.

Run: python 02_nested_values.py ship --address '{"city":"Gdansk"}' --labels '{"speed":"express"}'
"""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Module


class AddressSchema(BaseSchema):
    city: str


class ShipmentSchema(BaseSchema):
    address: AddressSchema | None = AddressSchema(city="Warsaw")
    labels: dict[str, str]


class RouteSchema(BaseSchema):
    destination: str
    speed: str


@cli
async def ship(request: ShipmentSchema) -> RouteSchema:
    """Choose a destination and shipping speed."""
    return RouteSchema(
        destination=request.address.city if request.address else "pickup",
        speed=request.labels.get("speed", "standard"),
    )


terminal = CLI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
