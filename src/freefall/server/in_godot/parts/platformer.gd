extends CharacterBody2D
## Walks with left and right, jumps with space or up.

@export var speed := 300.0
@export var jump := 620.0
@export var gravity := 1300.0
@export var jumps := 1  # 2 is a double jump

var _left := 0
var _start := Vector2.ZERO


func _ready() -> void:
	_start = position


func _physics_process(delta: float) -> void:
	velocity.y += gravity * delta
	if is_on_floor():
		_left = jumps
	if _wants_to_jump() and _left > 0:
		velocity.y = -jump
		_left -= 1
	var way := Input.get_axis("ui_left", "ui_right")
	way += float(Input.is_physical_key_pressed(KEY_D)) - float(Input.is_physical_key_pressed(KEY_A))
	velocity.x = clampf(way, -1, 1) * speed
	move_and_slide()
	if has_node("Picture") and way != 0:
		$Picture.flip_h = way < 0
	if position.y > _start.y + 900:  # fell out of the world
		position = _start
		velocity = Vector2.ZERO


func _wants_to_jump() -> bool:
	return Input.is_action_just_pressed("ui_accept") or Input.is_action_just_pressed("ui_up")
