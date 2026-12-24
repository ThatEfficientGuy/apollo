extends Node2D
## Snake. The arrows turn it. It grows with each apple and must not bite itself.

@export var area := Vector2(1152, 648)  # the size of the field
@export var each := 0.12  # seconds for one step
@export var cell := 32

var _body: Array[Vector2i] = []
var _way := Vector2i.RIGHT
var _next := Vector2i.RIGHT
var _apple := Vector2i.ZERO
var _time := 0.0
var _over := false
@onready var _cells := Vector2i(area) / cell


func _ready() -> void:
	_body = [Vector2i(6, 8), Vector2i(5, 8), Vector2i(4, 8)]
	_new_apple()


func _new_apple() -> void:
	_apple = Vector2i(randi() % _cells.x, randi() % _cells.y)
	while _apple in _body:
		_apple = Vector2i(randi() % _cells.x, randi() % _cells.y)


func _unhandled_input(event: InputEvent) -> void:
	var turns := {"ui_up": Vector2i.UP, "ui_down": Vector2i.DOWN, "ui_left": Vector2i.LEFT, "ui_right": Vector2i.RIGHT}
	for key in turns:
		if event.is_action_pressed(key) and turns[key] != -_way:
			_next = turns[key]
	if _over and event.is_action_pressed("ui_accept"):
		get_tree().reload_current_scene()


func _process(delta: float) -> void:
	_time += delta
	if _over or _time < each:
		return
	_time = 0.0
	_way = _next
	var head := (_body[0] + _way + _cells) % _cells
	if head in _body:
		_over = true
		$Over/Words.show()
		return
	_body.push_front(head)
	if head == _apple:
		get_tree().call_group("score", "add", 1)
		_new_apple()
	else:
		_body.pop_back()
	queue_redraw()


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, area), Color("16321f"))
	draw_circle((Vector2(_apple) + Vector2(0.5, 0.5)) * cell, cell * 0.42, Color("e5484d"))
	for i in _body.size():
		draw_rect(Rect2(Vector2(_body[i]) * cell, Vector2(cell, cell)).grow(-2), Color("8edb7c") if i == 0 else Color("2f9e44"))
