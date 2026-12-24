extends Area2D
## Who is in it moves slowly and sinks slowly.

@export var times := 0.5


func _ready() -> void:
	body_entered.connect(_change.bind(times))
	body_exited.connect(_change.bind(1.0 / times))


func _change(body: Node, by: float) -> void:
	for what in ["speed", "gravity"]:
		if what in body:
			body.set(what, body.get(what) * by)
