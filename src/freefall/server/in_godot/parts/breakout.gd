extends Node2D
## Breakout. Left and right or the mouse move the paddle, space starts the ball.

@export var area := Vector2(1152, 648)  # the size of the field
@export var ball_speed := 430.0
@export var rows := 5
@export var columns := 12

var _way := Vector2.ZERO
var _bricks: Array[ColorRect] = []
var _mouse := 0.0


func _ready() -> void:
	var colors := [Color("e5484d"), Color("ff922b"), Color("ffd43b"), Color("2fbf71"), Color("4da6ff")]
	var wide := (area.x - 80) / columns
	for y in rows:
		for x in columns:
			var brick := ColorRect.new()
			brick.color = colors[y % colors.size()]
			brick.size = Vector2(wide - 6, 24)
			brick.position = Vector2(40 + x * wide + 3, 80 + y * 30)
			add_child(brick)
			_bricks.append(brick)


func _process(delta: float) -> void:
	var way := Input.get_axis("ui_left", "ui_right")
	$Paddle.position.x += way * 700 * delta
	var mouse := get_global_mouse_position().x
	if mouse != _mouse and way == 0:
		$Paddle.position.x = mouse
	_mouse = mouse
	$Paddle.position.x = clampf($Paddle.position.x, 70, area.x - 70)
	if _way == Vector2.ZERO:  # it lies on the paddle
		$Ball.position = $Paddle.position + Vector2(0, -24)
		if Input.is_action_just_pressed("ui_accept") or Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT):
			_way = Vector2(randf_range(-0.5, 0.5), -1).normalized()
		return
	$Ball.position += _way * ball_speed * delta
	var at: Vector2 = $Ball.position
	if at.x < 10 or at.x > area.x - 10:
		_way.x = absf(_way.x) if at.x < 10 else -absf(_way.x)
	if at.y < 10:
		_way.y = absf(_way.y)
	if _way.y > 0 and absf(at.x - $Paddle.position.x) < 74 and absf(at.y - $Paddle.position.y) < 18:
		_way = Vector2((at.x - $Paddle.position.x) / 74, -1).normalized()
	for brick in _bricks:
		if brick.get_rect().grow(8).has_point(at):
			var side := absf(at.x - brick.get_rect().get_center().x) > brick.size.x / 2
			_way = Vector2(-_way.x, _way.y) if side else Vector2(_way.x, -_way.y)
			_bricks.erase(brick)
			brick.queue_free()
			get_tree().call_group("score", "add", 1)
			break
	if _bricks.is_empty() or at.y > area.y + 20:
		if _bricks.is_empty():
			get_tree().reload_current_scene()
		_way = Vector2.ZERO
		if get_tree().has_group("health") and not _bricks.is_empty():
			get_tree().call_group("health", "lose", 1)
