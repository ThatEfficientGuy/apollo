extends Node2D
## Pong. You are on the left: W and S or the arrows. The computer is on the right.

@export var area := Vector2(1152, 648)  # the size of the field
@export var ball_speed := 420.0
@export var paddle_speed := 460.0
@export var computer_speed := 330.0

var _way := Vector2.RIGHT
var _speed := 0.0
var _points := [0, 0]


func _ready() -> void:
	_serve(1)


func _serve(side: int) -> void:
	$Ball.position = area / 2
	_way = Vector2(side, randf_range(-0.6, 0.6)).normalized()
	_speed = ball_speed


func _process(delta: float) -> void:
	var up := Input.is_action_pressed("ui_up") or Input.is_physical_key_pressed(KEY_W)
	var down := Input.is_action_pressed("ui_down") or Input.is_physical_key_pressed(KEY_S)
	$You.position.y += (float(down) - float(up)) * paddle_speed * delta
	$Computer.position.y = move_toward($Computer.position.y, $Ball.position.y, computer_speed * delta)
	for paddle in [$You, $Computer]:
		paddle.position.y = clampf(paddle.position.y, 60, area.y - 60)
	$Ball.position += _way * _speed * delta
	if $Ball.position.y < 12 or $Ball.position.y > area.y - 12:
		_way.y = -_way.y
		$Ball.position.y = clampf($Ball.position.y, 12, area.y - 12)
	_hit($You, 1)
	_hit($Computer, -1)
	if $Ball.position.x < -20:
		_point(1)
	elif $Ball.position.x > area.x + 20:
		_point(0)


func _hit(paddle: Node2D, side: int) -> void:
	var away: Vector2 = $Ball.position - paddle.position
	if absf(away.x) < 22 and absf(away.y) < 62 and signf(_way.x) != side:
		_way = Vector2(side, away.y / 62).normalized()
		_speed *= 1.05


func _point(who: int) -> void:
	_points[who] += 1
	$Points/Label.text = "%d   %d" % _points
	_serve(1 if who == 0 else -1)
