extends Node
## Put it under the player: it runs faster while Shift is held.

@export var key: Key = KEY_SHIFT
@export var times := 1.8

var _normal := 0.0


func _ready() -> void:
	_normal = get_parent().speed


func _process(_delta: float) -> void:
	get_parent().speed = _normal * (times if Input.is_physical_key_pressed(key) else 1.0)
