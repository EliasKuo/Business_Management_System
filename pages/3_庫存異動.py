
import streamlit as st

from database import (
    SessionLocal,
    Product,
    ProductUnit,
    InventoryMovement
)

st.set_page_config(
    page_title="庫存異動",
    page_icon="📦",
    layout="wide"
)

st.title("📦 庫存異動")
st.caption("一次處理多個商品，並支援每個商品同時輸入不同單位。")


def get_unit_factor(unit_id, unit_map):
    """計算指定單位相當於多少基本單位。"""

    unit = unit_map[unit_id]
    factor = unit.conversion_factor
    parent_id = unit.parent_unit_id
    visited = {unit_id}

    while parent_id is not None:
        if parent_id in visited:
            raise ValueError("單位換算設定有循環。")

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

    # 預先取得所有商品的單位及庫存
    product_data = {}

    for product in products:

        units = db.query(ProductUnit).filter(
            ProductUnit.product_id == product.id
        ).all()

        unit_map = {
            unit.id: unit for unit in units
        }

        unit_list = [
            {
                "name": product.unit,
                "factor": 1
            }
        ]

        for unit in units:
            factor = get_unit_factor(unit.id, unit_map)

            unit_list.append({
                "name": unit.unit_name,
                "factor": factor
            })

        # 由小單位排到大單位
        unit_list.sort(
            key=lambda x: x["factor"]
        )

        movements = db.query(InventoryMovement).filter(
            InventoryMovement.product_id == product.id
        ).all()

        current_stock = sum(
            movement.quantity for movement in movements
        )

        product_data[product.id] = {
            "product": product,
            "units": unit_list,
            "current_stock": current_stock
        }

    st.subheader("一、目前商品庫存")

    with st.expander("查看所有商品庫存", expanded=True):

        for product in products:
            data = product_data[product.id]

            col1, col2, col3 = st.columns([2, 1, 1])

            with col1:
                st.write(f"**{product.name}**")

            with col2:
                st.write(
                    f"{data['current_stock']} {product.unit}"
                )

            with col3:
                if data["current_stock"] <= product.min_stock:
                    st.warning("庫存不足")
                else:
                    st.write("正常")

    st.divider()
    st.subheader("二、批次新增庫存異動")

    st.caption(
        "可以一次輸入多個商品。"
        "沒有異動的單位請保持 0，系統不會建立該筆紀錄。"
    )

    with st.form("batch_movement_form"):

        movement_options = {
            "進貨": "purchase",
            "銷售": "sale",
            "贈送": "gift",
            "庫存調整": "adjustment"
        }

        movement_label = st.selectbox(
            "異動類型",
            list(movement_options.keys())
        )

        movement_type = movement_options[movement_label]

        if movement_type == "adjustment":

            adjustment_direction = st.radio(
                "調整方向",
                ["增加庫存", "減少庫存"],
                horizontal=True
            )

        else:
            adjustment_direction = None

        st.divider()

        operator_name = st.text_input(
            "操作人員",
            placeholder="請輸入姓名"
        )

        note = st.text_input(
            "備註",
            placeholder="例如：供應商進貨、客戶贈送"
        )

        st.divider()
        st.markdown("### 商品異動明細")

        product_inputs = {}

        for product in products:

            data = product_data[product.id]
            current_stock = data["current_stock"]

            st.markdown(f"#### {product.name}")

            st.caption(
                f"目前庫存：{current_stock} {product.unit}"
                f"｜安全庫存：{product.min_stock} {product.unit}"
            )

            unit_inputs = {}

            unit_columns = st.columns(
                min(len(data["units"]), 4)
            )

            for index, unit_info in enumerate(data["units"]):

                unit_name = unit_info["name"]
                factor = unit_info["factor"]

                key = f"batch_{product.id}_{index}"

                with unit_columns[index % len(unit_columns)]:

                    quantity = st.number_input(
                        f"{unit_name}（1 = {factor} {product.unit}）",
                        min_value=0,
                        value=0,
                        step=1,
                        key=key
                    )

                unit_inputs[key] = {
                    "unit_name": unit_name,
                    "factor": factor
                }

            product_inputs[product.id] = {
                "current_stock": current_stock,
                "product": product,
                "unit_inputs": unit_inputs
            }

            st.divider()

        submitted = st.form_submit_button(
            "確認批次異動",
            type="primary"
        )

        if submitted:

            if not operator_name.strip():
                st.error("請輸入操作人員。")

            elif movement_type == "adjustment" and not note.strip():
                st.error("庫存調整必須填寫原因。")

            else:

                # 先檢查全部商品，確認無誤後才儲存
                pending_movements = []
                errors = []
                total_products = 0

                for product_id, data in product_inputs.items():

                    product = data["product"]
                    current_stock = data["current_stock"]

                    product_base_quantity = 0
                    product_movements = []

                    for key, unit_info in data["unit_inputs"].items():

                        quantity = int(
                            st.session_state[key]
                        )

                        if quantity == 0:
                            continue

                        factor = unit_info["factor"]
                        base_quantity = quantity * factor

                        if movement_type in ["purchase"]:
                            signed_quantity = base_quantity

                        elif movement_type in ["sale", "gift"]:
                            signed_quantity = -base_quantity

                        elif movement_type == "adjustment":

                            if adjustment_direction == "增加庫存":
                                signed_quantity = base_quantity
                            else:
                                signed_quantity = -base_quantity

                        product_base_quantity += signed_quantity

                        product_movements.append({
                            "quantity": signed_quantity,
                            "input_quantity": quantity,
                            "input_unit": unit_info["unit_name"],
                            "conversion_factor": factor
                        })

                    if not product_movements:
                        continue

                    new_stock = current_stock + product_base_quantity

                    if new_stock < 0:
                        errors.append(
                            f"{product.name}：庫存不足，"
                            f"目前只有 {current_stock} {product.unit}，"
                            f"本次異動後會變成 {new_stock} {product.unit}。"
                        )

                    pending_movements.extend([
                        {
                            "product_id": product_id,
                            "movement_type": movement_type,
                            "quantity": item["quantity"],
                            "input_quantity": item["input_quantity"],
                            "input_unit": item["input_unit"],
                            "conversion_factor": item["conversion_factor"],
                            "operator_name": operator_name.strip(),
                            "note": note.strip()
                        }
                        for item in product_movements
                    ])

                    total_products += 1

                if not pending_movements:
                    st.error("請至少輸入一項商品的異動數量。")

                elif errors:

                    for error in errors:
                        st.error(error)

                    st.warning(
                        "批次異動尚未儲存，請修正庫存不足的商品。"
                    )

                else:

                    try:

                        for item in pending_movements:

                            movement = InventoryMovement(
                                product_id=item["product_id"],
                                movement_type=item["movement_type"],
                                quantity=item["quantity"],
                                input_quantity=item["input_quantity"],
                                input_unit=item["input_unit"],
                                conversion_factor=item["conversion_factor"],
                                operator_name=item["operator_name"],
                                note=item["note"]
                            )

                            db.add(movement)

                        # 一次提交全部異動
                        db.commit()

                        st.success(
                            f"批次異動成功！共處理 {total_products} 個商品，"
                            f"建立 {len(pending_movements)} 筆異動紀錄。"
                        )

                        st.rerun()

                    except Exception as e:

                        db.rollback()

                        st.error(
                            f"儲存失敗，所有異動均未完成：{e}"
                        )

    st.divider()
    st.subheader("三、最近庫存異動紀錄")

    recent_movements = db.query(
        InventoryMovement
    ).order_by(
        InventoryMovement.created_at.desc(),
        InventoryMovement.id.desc()
    ).limit(30).all()

    if recent_movements:

        display_names = {
            "purchase": "進貨",
            "sale": "銷售",
            "gift": "贈送",
            "adjustment": "庫存調整"
        }

        for movement in recent_movements:

            product = db.query(Product).filter(
                Product.id == movement.product_id
            ).first()

            product_name = (
                product.name if product else "已不存在的商品"
            )

            product_unit = (
                product.unit if product else "基本單位"
            )

            name = display_names.get(
                movement.movement_type,
                movement.movement_type
            )

            sign = "+" if movement.quantity > 0 else ""

            with st.container(border=True):

                st.write(
                    f"**{product_name}｜{name}**　"
                    f"{movement.created_at.strftime('%Y-%m-%d %H:%M:%S')}"
                )

                st.write(
                    f"輸入數量：{movement.input_quantity} "
                    f"{movement.input_unit}"
                )

                st.write(
                    f"庫存變化：{sign}{movement.quantity} "
                    f"{product_unit}"
                )

                st.caption(
                    f"操作人員：{movement.operator_name or '未填寫'}"
                    f"　備註：{movement.note or '無'}"
                )

    else:
        st.info("目前還沒有庫存異動紀錄。")

finally:
    db.close()
