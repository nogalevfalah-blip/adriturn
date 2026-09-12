from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import List
import uuid


@dataclass
class Person:
    username: str
    name: str
    seat: str
    task: str
    country: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    added_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    @staticmethod
    def from_dict(d: dict) -> "Person":
        return Person(
            id=d.get("id", str(uuid.uuid4())),
            username=d["username"],
            name=d["name"],
            seat=d.get("seat", ""),
            task=d.get("task", ""),
            country=d.get("country", ""),
            added_at=d.get("added_at", datetime.now().isoformat(timespec="seconds")),
        )


@dataclass
class Line:
    name: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    people: List[Person] = field(default_factory=list)

    @staticmethod
    def from_dict(d: dict) -> "Line":
        return Line(
            id=d.get("id", str(uuid.uuid4())),
            name=d.get("name", ""),
            people=[Person.from_dict(p) for p in d.get("people", [])],
        )

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "people": [asdict(p) for p in self.people]}


@dataclass
class State:
    lines: List[Line] = field(default_factory=list)

    @staticmethod
    def from_dict(d: dict) -> "State":
        return State(lines=[Line.from_dict(l) for l in d.get("lines", [])])

    def to_dict(self) -> dict:
        return {"lines": [l.to_dict() for l in self.lines]}

    @staticmethod
    def empty() -> "State":
        return State(lines=[Line(name="תור 1")])
