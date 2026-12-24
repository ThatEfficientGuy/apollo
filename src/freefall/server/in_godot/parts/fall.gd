extends Node
## Under the player: falling out of the world costs a life, or all of them.

@export var harm := 1
@export var deep := 800.0  # how far below the start that is

var _start := Vector2.ZERO
var _down := false


func _ready() -> void:
	_start = get_parent().position


func _physics_process(_delta: float) -> void:
	var from: Vector2 = get_parent()._start if "_start" in get_parent() else _start
	var down: bool = get_parent().position.y > from.y + deep
	if down and not _down:
		if get_tree().has_group("health"):
			get_tree().call_group("health", "lose", harm)
		else:
			get_tree().reload_current_scene.call_deferred()
	_down = down
