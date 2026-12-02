"""QGraphicsScene uses original pixel coordinates, never thumbnail coordinates."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPen, QPixmap
from PySide6.QtWidgets import QGraphicsItem, QGraphicsScene, QGraphicsView

from frontend_2.app.ui.annotations.geometry import clamp, move, rectangle, valid


class AnnotationCanvas(QGraphicsView):
    created = Signal(object)
    changed = Signal(str, object)
    selected = Signal(str)
    delete_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("annotationCanvas")
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QBrush(QColor("#17243b")))
        self.pixmap_item = self.scene().addPixmap(QPixmap())
        self.pixmap_item.setZValue(-10)
        self.ghost = self.scene().addRect(QRectF(), QPen(QColor("white")))
        self.ghost.setZValue(10)
        self.ghost.hide()
        self._overlays = []
        self.boxes, self.colors = [], {}
        self.selected_id = ""
        self.width_px = self.height_px = 0
        self.mode = "select"
        self.editable = self.can_draw = False
        self.show_boxes = self.show_names = True
        self._gesture = None
        self._fitted = True
        self._fitting = False
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def clear_image(self):
        self._gesture = None
        self.ghost.hide()
        self.width_px = self.height_px = 0
        self.pixmap_item.setPixmap(QPixmap())
        self.render([], {}, "")
        self.scene().setSceneRect(QRectF())

    def set_image(self, raw, width, height):
        image = QImage.fromData(raw, "PNG")
        if image.isNull() or (image.width(), image.height()) != (width, height):
            raise ValueError("Размер полноразмерного изображения не совпадает с оригиналом")
        self.width_px, self.height_px = width, height
        self.pixmap_item.setPixmap(QPixmap.fromImage(image))
        self.scene().setSceneRect(0, 0, width, height)
        self.fit()

    def fit(self):
        if self._fitting:
            return
        self._fitting = True
        try:
            self.resetTransform()
            if self.width_px and self.height_px:
                self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            self._fitted = True
        finally:
            self._fitting = False

    def zoom(self, factor):
        if not self.width_px:
            return
        current = self.transform().m11()
        if 0.005 <= current * factor <= 300:
            self.scale(factor, factor)
            self._fitted = False
            self.render(self.boxes, self.colors, self.selected_id)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_fitted", False) and self.width_px:
            self.fit()

    def render(self, boxes, colors, selected):
        self.boxes, self.colors, self.selected_id = boxes, colors, selected
        for item in self._overlays:
            self.scene().removeItem(item)
        self._overlays.clear()
        if not self.show_boxes:
            return
        for box in boxes:
            g = box["geometry"]
            if not valid(g, self.width_px, self.height_px):
                continue
            cls = colors.get(box["class_id"], {})
            color = QColor(cls.get("color_hex", "#ffcc00"))
            pen = QPen(color)
            pen.setCosmetic(True)
            pen.setWidth(3 if box["id"] == selected else 1)
            rect = self.scene().addRect(g["x"], g["y"], g["width"], g["height"], pen)
            self._overlays.append(rect)
            if self.show_names:
                label = self.scene().addSimpleText(cls.get("name", box["class_id"]))
                label.setBrush(QBrush(color))
                label.setPos(g["x"], g["y"])
                label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                self._overlays.append(label)
            if box["id"] == selected and self.editable:
                size = 8 / max(self.transform().m11(), .0001)
                handle = self.scene().addRect(g["x"] + g["width"] - size/2,
                                              g["y"] + g["height"] - size/2, size, size, pen, QBrush(color))
                self._overlays.append(handle)

    def _point(self, event):
        p = self.mapToScene(event.position().toPoint())
        return (p.x(), p.y())

    def wheelEvent(self, event):
        if self._gesture is None:
            self.zoom(1.2 if event.angleDelta().y() > 0 else 1/1.2)
        event.accept()

    def mousePressEvent(self, event):
        if not self.width_px:
            return
        pos = event.position().toPoint()
        pt = self._point(event)
        if event.button() == Qt.MouseButton.MiddleButton or self.mode == "pan":
            self._gesture = ("pan", pt, pos, None, None)
        elif event.button() == Qt.MouseButton.LeftButton:
            if self.mode == "draw" and self.editable and self.can_draw:
                self._gesture = ("draw", pt, pos, None, None)
            else:
                hit = None
                resize = False
                if self.show_boxes:
                    for box in reversed(self.boxes):
                        g = box["geometry"]
                        if not valid(g, self.width_px, self.height_px):
                            continue
                        corner = self.mapFromScene(QPointF(g["x"]+g["width"], g["y"]+g["height"]))
                        if box["id"] == self.selected_id and (corner-pos).manhattanLength() <= 12:
                            hit, resize = box, True
                            break
                        if g["x"] <= pt[0] <= g["x"]+g["width"] and g["y"] <= pt[1] <= g["y"]+g["height"]:
                            hit = box
                            break
                self.selected.emit(hit["id"] if hit else "")
                if hit and self.editable:
                    self._gesture = ("resize" if resize else "move", pt, pos, hit["id"], dict(hit["geometry"]))
        event.accept()

    def _geometry(self, gesture, point):
        mode, start, _, _, old = gesture
        w, h = self.width_px, self.height_px
        if mode == "draw":
            return rectangle(start, point, w, h)
        dx, dy = point[0]-start[0], point[1]-start[1]
        if mode == "move":
            return move(old, dx, dy, w, h)
        return {**old, "width": clamp(old["width"]+dx, 0, w-old["x"]),
                "height": clamp(old["height"]+dy, 0, h-old["y"])}

    def mouseMoveEvent(self, event):
        g = self._gesture
        if g is None:
            return
        if g[0] == "pan":
            p = event.position().toPoint()
            delta = p-g[2]
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()-delta.y())
            self._gesture = (g[0], g[1], p, None, None)
            self._fitted = False
        else:
            value = self._geometry(g, self._point(event))
            self.ghost.setRect(value["x"], value["y"], value["width"], value["height"])
            self.ghost.show()
        event.accept()

    def mouseReleaseEvent(self, event):
        g = self._gesture
        self._gesture = None
        self.ghost.hide()
        if g and g[0] != "pan" and self.editable:
            value = self._geometry(g, self._point(event))
            if valid(value, self.width_px, self.height_px):
                if g[0] == "draw":
                    if self.can_draw and (event.position().toPoint()-g[2]).manhattanLength() >= 3:
                        self.created.emit(value)
                else:
                    self.changed.emit(g[3], value)
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._gesture = None
            self.ghost.hide()
        elif event.key() == Qt.Key.Key_Delete and self.editable:
            self.delete_requested.emit()
        else:
            super().keyPressEvent(event)
