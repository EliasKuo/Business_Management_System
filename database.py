
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Float,
    DateTime,
    ForeignKey,
    text
)
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime


# -------------------------
# 資料庫連線
# -------------------------

DATABASE_URL = "sqlite:///business.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)

Base = declarative_base()


# -------------------------
# 商品資料表
# -------------------------

class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    category = Column(String(50))
    unit = Column(String(20), default="個")

    cost_price = Column(Float, default=0)
    sale_price = Column(Float, default=0)

    min_stock = Column(Integer, default=0)

    created_at = Column(DateTime, default=datetime.now)


# -------------------------
# 商品單位換算資料表
# -------------------------

class ProductUnit(Base):
    __tablename__ = "product_units"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)

    # 單位名稱，例如：手、箱、大箱
    unit_name = Column(String(20), nullable=False)

    # 這個單位換算成上一層單位的數量
    # 例如：1 箱 = 4 手，這裡就是 4
    conversion_factor = Column(Integer, nullable=False)

    # 上一層單位的資料 ID；沒有上一層時代表基本單位
    parent_unit_id = Column(Integer, ForeignKey("product_units.id"), nullable=True)

    created_at = Column(DateTime, default=datetime.now)


# -------------------------
# 庫存異動紀錄資料表
# -------------------------

class InventoryMovement(Base):
    __tablename__ = "inventory_movements"

    id = Column(Integer, primary_key=True, index=True)

    product_id = Column(
        Integer,
        ForeignKey("products.id"),
        nullable=False
    )

    # purchase / sale / adjustment / gift
    movement_type = Column(String(30), nullable=False)

    # 正數增加，負數減少，使用基本單位計算
    quantity = Column(Integer, nullable=False)

    # 原始輸入數量及單位
    input_quantity = Column(Integer)
    input_unit = Column(String(20))

    # 異動當時的換算比例
    conversion_factor = Column(Integer)

    # 操作人員
    operator_name = Column(String(100))

    note = Column(String(200))

    created_at = Column(DateTime, default=datetime.now)


class InventoryCount(Base):
    __tablename__ = "inventory_counts"

    id = Column(Integer, primary_key=True, index=True)
    count_date = Column(String(10), nullable=False)
    shift = Column(String(20), nullable=False)
    operator_name = Column(String(100), nullable=False)
    note = Column(String(200))
    created_at = Column(DateTime, default=datetime.now)


class InventoryCountItem(Base):
    __tablename__ = "inventory_count_items"

    id = Column(Integer, primary_key=True, index=True)

    count_id = Column(
        Integer,
        ForeignKey("inventory_counts.id"),
        nullable=False
    )

    product_id = Column(
        Integer,
        ForeignKey("products.id"),
        nullable=False
    )

    # 盤點當下的帳面庫存
    book_quantity = Column(Integer, nullable=False)

    # 實際盤點數量，統一換算成基本單位
    actual_quantity = Column(Integer, nullable=False)

    # 保留員工原本輸入的數量及單位
    input_quantity = Column(Integer, nullable=False)
    input_unit = Column(String(20), nullable=False)
    conversion_factor = Column(Integer, nullable=False)

    # 實際數量 - 帳面數量
    difference = Column(Integer, nullable=False)

    created_at = Column(DateTime, default=datetime.now)
class InventoryCountUnitDetail(Base):
    __tablename__ = "inventory_count_unit_details"

    id = Column(Integer, primary_key=True, index=True)
    count_item_id = Column(
        Integer,
        ForeignKey("inventory_count_items.id"),
        nullable=False
    )
    unit_name = Column(String(20), nullable=False)
    input_quantity = Column(Integer, nullable=False)
    conversion_factor = Column(Integer, nullable=False)
    base_quantity = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.now)
# -------------------------
# 資料庫初始化與舊資料庫升級
# -------------------------

def initialize_db():
    Base.metadata.create_all(bind=engine)

    with engine.begin() as connection:
        columns = connection.execute(
            text("PRAGMA table_info(inventory_movements)")
        ).fetchall()

        existing_columns = {column[1] for column in columns}

        new_columns = {
            "input_quantity": "INTEGER",
            "input_unit": "VARCHAR(20)",
            "conversion_factor": "INTEGER",
            "operator_name": "VARCHAR(100)"
        }

        for column_name, column_type in new_columns.items():
            if column_name not in existing_columns:
                connection.execute(text(
                    f"ALTER TABLE inventory_movements ADD COLUMN {column_name} {column_type}"
                ))

        # 檢查商品單位表是否有上一層單位欄位
        unit_columns = connection.execute(
            text("PRAGMA table_info(product_units)")
        ).fetchall()

        existing_unit_columns = {column[1] for column in unit_columns}

        if "parent_unit_id" not in existing_unit_columns:
            connection.execute(text(
                "ALTER TABLE product_units ADD COLUMN parent_unit_id INTEGER"
            ))