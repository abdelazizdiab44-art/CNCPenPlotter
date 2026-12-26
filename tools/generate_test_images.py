"""
توليد مجموعة صور اختبار هندسية وخطية واضحة داخل مجلد test_images
لتجربة رفع الصور ومشاهدة المسار على مجسم PenBot A4.
"""

from pathlib import Path
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication


def create_test_images(output_dir: str = str(Path(__file__).resolve().parent.parent / "test_images")):
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)

    # 1. مربع داخل مستطيل
    img1 = QImage(400, 400, QImage.Format_RGB32)
    img1.fill(Qt.white)
    p = QPainter(img1)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(0, 0, 0), 8))
    p.drawRect(60, 60, 280, 280)
    p.drawRect(120, 120, 160, 160)
    p.end()
    img1.save(str(folder / "01_squares.png"))

    # 2. دائرتان متداخلتان
    img2 = QImage(400, 400, QImage.Format_RGB32)
    img2.fill(Qt.white)
    p = QPainter(img2)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(0, 0, 0), 8))
    p.drawEllipse(QPointF(200, 200), 130, 130)
    p.drawEllipse(QPointF(200, 200), 65, 65)
    p.end()
    img2.save(str(folder / "02_circles.png"))

    # 3. مثلث وأشكال بسيطة
    img3 = QImage(400, 400, QImage.Format_RGB32)
    img3.fill(Qt.white)
    p = QPainter(img3)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(0, 0, 0), 8))
    tri = QPolygonF([QPointF(200, 65), QPointF(340, 320), QPointF(60, 320)])
    p.drawPolygon(tri)
    p.drawLine(130, 195, 270, 195)
    p.end()
    img3.save(str(folder / "03_triangle.png"))

    # 4. إطار متدرج وخطوط متقاطعة
    img4 = QImage(400, 400, QImage.Format_RGB32)
    img4.fill(Qt.white)
    p = QPainter(img4)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(0, 0, 0), 8))
    p.drawRect(55, 55, 290, 290)
    p.drawLine(55, 55, 345, 345)
    p.drawLine(345, 55, 55, 345)
    p.end()
    img4.save(str(folder / "04_cross_frame.png"))

    print("تم إنشاء صور الاختبار في مجلد:", folder.resolve())


if __name__ == "__main__":
    app = QApplication([])
    create_test_images()
