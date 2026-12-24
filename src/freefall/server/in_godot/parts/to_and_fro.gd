extends AnimatableBody2D
## Goes to and fro, and carries who stands on it.

@export var way := Vector2(200, 0)
@export var seconds := 2.0  # for one way


func _ready() -> void:
	var from := position
	var path := create_tween().set_loops().set_trans(Tween.TRANS_SINE).set_process_mode(Tween.TWEEN_PROCESS_PHYSICS)
	path.tween_property(self, "position", from + way, seconds)
	path.tween_property(self, "position", from, seconds)
