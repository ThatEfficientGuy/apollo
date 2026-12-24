extends Node
## A key that starts the scene again.

@export var key: Key = KEY_R


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS


func _process(_delta: float) -> void:
	if Input.is_physical_key_pressed(key):
		get_tree().paused = false
		get_tree().reload_current_scene.call_deferred()
