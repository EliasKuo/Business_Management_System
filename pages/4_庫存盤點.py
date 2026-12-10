
import streamlit as st
from datetime import date

from database import (
    SessionLocal,
    Product,
    ProductUnit,
    InventoryMovement,
    InventoryCount,
    InventoryCountItem,
    InventoryCountUnitDetail,
    initialize_db
)

st.set_page_config(
    page_title="庫存盤點",
    page_icon="📋",
    layout="wide"
)

st.title("📋 早班／晚班庫存盤點")
st.caption("記錄實際庫存，並與系統帳面庫存比較。")

initialize_db()


def get_unit_factor(unit_id, unit_map):
    """計算一個單位等於多少基本單位。"""

    unit = unit_map[unit_id]
    factor = unit.conversion_factor
    parent_id = unit.parent_unit_id
    visited = {unit_id}

    while parent_id is not None:
        if parent_id in visited:
            raise ValueError("單位換算設定出現循環。")

        visited.add(parent_id)
        parent = unit_map.get(parent_id)

        if parent is None:
            raise ValueError("找不到上一層單位。")

        factor *= parent.conversion_factor
        parent_id = parent.parent_unit_id

    return factor


db = SessionLocal()

try:
    products = db.query(Product).order_by(Product.name).all()

    if not products:
        st.info("請先到商品管理新增商品。")
        st.stop()

    st.subheader("一、盤點基本資料")

    col1, col2 = st.columns(2)

    with col1:
        count_date = st.date_input(
            "盤點日期",
            value=date.today()
        )

    with col2:
        shift = st.selectbox(
            "盤點班別",
            ["早班", "晚班"]
        )

    operator_name = st.text_input(
        "盤點人員",
        placeholder="請輸入姓名"
    )

    note = st.text_input(
        "盤點備註",
        placeholder="例如：交接盤點"
    )

    st.divider()
    st.subheader("二、商品實際數量")

    st.caption(
        "每個商品會顯示所有已設定單位。"
        "請分別輸入各單位的實際數量，沒有庫存的單位填 0。"
    )

    product_inputs = {}

    with st.form("inventory_count_form"):

        for product in products:

            units = db.query(ProductUnit).filter(
                ProductUnit.product_id == product.id
            ).all()

            unit_map = {
                unit.id: unit for unit in units
            }

            # 計算每個單位對應的基本單位數量
            unit_list = []

            for unit in units:
                factor = get_unit_factor(unit.id, unit_map)

                unit_list.append({
                    "name": unit.unit_name,
                    "factor": factor
                })

            # 小單位排前面
            unit_list.sort(
                key=lambda x: x["factor"]
            )

            movements = db.query(InventoryMovement).filter(
                InventoryMovement.product_id == product.id
            ).all()

            book_quantity = sum(
                movement.quantity for movement in movements
            )

            st.markdown(f"### {product.name}")

            st.caption(
                f"目前帳面庫存：{book_quantity} {product.unit}"
            )

            st.write("實際盤點數量")

            # 基本單位也一定會顯示
            all_units = [
                {
                    "name": product.unit,
                    "factor": 1
                }
            ] + unit_list

            input_keys = {}

            # 每個單位獨立輸入
            columns = st.columns(min(len(all_units), 4))

            for index, unit_info in enumerate(all_units):

                unit_name = unit_info["name"]
                factor = unit_info["factor"]

                key = f"count_{product.id}_{index}"

                with columns[index % len(columns)]:
                    quantity = st.number_input(
                        f"{unit_name}（1單位={factor}{product.unit}）",
                        min_value=0,
                        value=0,
                        step=1,
                        key=key
                    )

                input_keys[key] = {
                    "unit_name": unit_name,
                    "factor": factor
                }

            product_inputs[product.id] = {
                "book_quantity": book_quantity,
                "input_keys": input_keys,
                "product": product
            }

            st.divider()

        submitted = st.form_submit_button(
            "儲存本次盤點",
            type="primary"
        )

        if submitted:

            if not operator_name.strip():
                st.error("請輸入盤點人員。")

            else:
                count_record = InventoryCount(
                    count_date=count_date.isoformat(),
                    shift=shift,
                    operator_name=operator_name.strip(),
                    note=note.strip()
                )

                db.add(count_record)
                db.flush()

                for product_id, data in product_inputs.items():

                    book_quantity = data["book_quantity"]

                    actual_quantity = 0
                    unit_details = []

                    # 將各單位換算成基本單位並加總
                    for key, unit_info in data["input_keys"].items():

                        quantity = int(
                            st.session_state[key]
                        )

                        factor = unit_info["factor"]

                        base_quantity = quantity * factor

                        actual_quantity += base_quantity

                        unit_details.append({
                            "unit_name": unit_info["unit_name"],
                            "input_quantity": quantity,
                            "conversion_factor": factor,
                            "base_quantity": base_quantity
                        })

                    difference = actual_quantity - book_quantity

                    # 儲存商品盤點總結果
                    count_item = InventoryCountItem(
                        count_id=count_record.id,
                        product_id=product_id,
                        book_quantity=book_quantity,
                        actual_quantity=actual_quantity,
                        input_quantity=actual_quantity,
                        input_unit=data["product"].unit,
                        conversion_factor=1,
                        difference=difference
                    )

                    db.add(count_item)
                    db.flush()

                    # 儲存各單位的盤點明細
                    for detail in unit_details:

                        db.add(
                            InventoryCountUnitDetail(
                                count_item_id=count_item.id,
                                unit_name=detail["unit_name"],
                                input_quantity=detail["input_quantity"],
                                conversion_factor=detail["conversion_factor"],
                                base_quantity=detail["base_quantity"]
                            )
                        )

                db.commit()

                st.success("盤點紀錄已成功儲存！")
                st.rerun()

    st.divider()
    st.subheader("三、歷史盤點紀錄")

    history = db.query(InventoryCount).order_by(
        InventoryCount.created_at.desc(),
        InventoryCount.id.desc()
    ).limit(20).all()

    if history:

        for record in history:

            with st.expander(
                    f"{record.count_date} "
                    f"{record.created_at.strftime('%H:%M')}｜{record.shift}"
                    f"｜盤點人員：{record.operator_name}"
            ):

                items = db.query(InventoryCountItem).filter(
                    InventoryCountItem.count_id == record.id
                ).all()

                for item in items:

                    product = db.query(Product).filter(
                        Product.id == item.product_id
                    ).first()

                    product_name = (
                        product.name if product else "已不存在的商品"
                    )

                    unit_name = (
                        product.unit if product else "基本單位"
                    )

                    st.markdown(f"**{product_name}**")

                    st.write(
                        f"帳面庫存：{item.book_quantity} {unit_name}"
                    )

                    st.write(
                        f"實際庫存：{item.actual_quantity} {unit_name}"
                    )

                    details = db.query(
                        InventoryCountUnitDetail
                    ).filter(
                        InventoryCountUnitDetail.count_item_id == item.id
                    ).all()

                    if details:
                        detail_text = "、".join(
                            f"{detail.input_quantity} {detail.unit_name}"
                            for detail in details
                        )

                        st.write(f"各單位盤點：{detail_text}")

                    if item.difference > 0:
                        result = f"多出 {item.difference} {unit_name}"

                    elif item.difference < 0:
                        result = f"短少 {abs(item.difference)} {unit_name}"

                    else:
                        result = "帳實相符"

                    st.write(f"盤點結果：{result}")
                    st.divider()

                st.caption(f"備註：{record.note or '無'}")

    else:
        st.info("目前尚無盤點紀錄。")

finally:
    db.close()
