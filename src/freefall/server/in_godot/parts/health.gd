extends Label
## The lives. Anything can take one: get_tree().call_group("health", "lose", 1)

signal empty

@export var lives := 3
@export var at_the_end := true  # start the scene again when none is left


func _ready() -> void:
	_show()


func lose(some: int) -> void:
	lives -= some
	_show()
	if lives <= 0:
		empty.emit()
	if lives <= 0 and at_the_end:
		get_tree().reload_current_scene.call_deferred()


func gain(some: int) -> void:
	lives += some
	_show()


func _show() -> void:
	text = "♥ ".repeat(maxi(lives, 0)).strip_edges()
