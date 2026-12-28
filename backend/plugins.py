"""A small original plugin contract for fixture events, with no camera/model inference."""
from dataclasses import dataclass
from .service import CASES

@dataclass(frozen=True)
class Detection:
    usecase: str
    confidence: float
    metadata: dict

class FixturePlugin:
    version='1.0.0-demo'
    def __init__(self,name):self.name=name
    def evaluate(self,detection:Detection,threshold:int):
        if detection.usecase!=self.name or detection.confidence*100<threshold:return None
        return {'usecase':self.name,'confidence':detection.confidence,'metadata':detection.metadata,'mode':'fixture_only','pluginVersion':self.version}

REGISTRY={name:FixturePlugin(name) for name in CASES}
