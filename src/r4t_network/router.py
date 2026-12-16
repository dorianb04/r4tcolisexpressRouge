"""Stateless API of the one explicitly public synthetic exercise."""

from fastapi import APIRouter, Response

from r4t_network.calculator import compare
from r4t_network.fixture import fixture
from r4t_network.models import Comparison, Parameters

router = APIRouter(prefix="/network-demo", tags=["Simulation réseau publique"])


@router.get("/comparison", response_model=Comparison)
def initial_comparison(response: Response):
    response.headers["X-R4T-Synthetic"] = "true"
    return compare(fixture())


@router.post("/comparison", response_model=Comparison)
def calculate(parameters: Parameters, response: Response):
    response.headers["X-R4T-Synthetic"] = "true"
    return compare(fixture(parameters))
