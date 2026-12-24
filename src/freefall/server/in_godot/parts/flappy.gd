extends Node2D
## Flappy bird. Space, up or a click makes it fly.

@export var area := Vector2(1152, 648)  # the size of the field
@export var gravity := 1400.0
@export var flap := 430.0
@export var speed := 220.0
@export var gap := 190.0

var _fall := 0.0
var _pipes: Array[Node2D] = []
var _started := false
var _over := false


func _ready() -> void:
	for i in 4:
		_pipes.append(_pipe(area.x + 100 + i * 330))


func _pipe(x: float) -> Node2D:
	var pipe := Node2D.new()
	for up in [true, false]:
		var part := ColorRect.new()
		part.color = Color("2f9e44")
		part.size = Vector2(80, 700)
		part.position = Vector2(-40, -gap / 2 - 700 if up else gap / 2)
		pipe.add_child(part)
	pipe.position = Vector2(x, randf_range(180, area.y - 180))
	add_child(pipe)
	move_child(pipe, 0)
	return pipe


func _flaps() -> bool:
	return Input.is_action_just_pressed("ui_accept") or Input.is_action_just_pressed("ui_up")


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed:
		_fly()


func _fly() -> void:
	if _over:
		get_tree().reload_current_scene()
	_started = true
	_fall = -flap


func _process(delta: float) -> void:
	if _flaps():
		_fly()
	if not _started or _over:
		return
	_fall += gravity * delta
	$Bird.position.y += _fall * delta
	$Bird.rotation = clampf(_fall / 900, -0.5, 1.0)
	for pipe in _pipes:
		var before := pipe.position.x
		pipe.position.x -= speed * delta
		if before >= $Bird.position.x and pipe.position.x < $Bird.position.x:
			get_tree().call_group("score", "add", 1)
		if absf(pipe.position.x - $Bird.position.x) < 62 and absf(pipe.position.y - $Bird.position.y) > gap / 2 - 16:
			_end()
		if pipe.position.x < -80:
			pipe.position = Vector2(pipe.position.x + 330 * 4, randf_range(180, area.y - 180))
	if $Bird.position.y > area.y + 20 or $Bird.position.y < -60:
		_end()


func _end() -> void:
	_over = true
	$Over/Words.show()
