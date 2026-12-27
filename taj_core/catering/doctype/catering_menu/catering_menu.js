frappe.ui.form.on("Catering Menu", {
  refresh(frm) {
    frm.set_df_property(
      "dish_lines",
      "description",
      __("Set Serving Qty on a dish row to change just that period and meal. Blank uses the dish default. Batch Cook uses its recipe.")
    );

    if (frm.is_new()) return;

    frm.add_custom_button(
      __("Copy Menu"),
      () => {
        const currentYear =
          frm.doc.menu_year ||
          new Date().getFullYear();

        const dialog = new frappe.ui.Dialog({
          title: __("Copy Menu"),
          fields: [
            {
              fieldname: "catering_name",
              fieldtype: "Data",
              label: __("Menu Name"),
              reqd: 1,
              default: frm.doc.catering_name
            },
            {
              fieldname: "menu_year",
              fieldtype: "Int",
              label: __("Menu Year"),
              reqd: 1,
              default: currentYear + 1
            },
            {
              fieldname: "version_no",
              fieldtype: "Int",
              label: __("Version"),
              reqd: 1,
              default: 1
            }
          ],
          primary_action_label: __("Create Copy"),
          primary_action(values) {
            dialog.hide();

            return frm
              .call(
                "copy_for_new_version",
                values
              )
              .then((r) => {
                const name =
                  r.message &&
                  r.message.name;

                if (name) {
                  frappe.set_route(
                    "Form",
                    "Catering Menu",
                    name
                  );
                }
              });
          }
        });

        dialog.show();
      },
      __("Actions")
    );
  }
});


// Catering purchase preview v1
frappe.ui.form.on('Catering Menu', {
  refresh(frm) {
    if (frm.is_new() || frm.is_dirty()) return;
    frm.add_custom_button(__('Purchase Requirements'), () => {
      const method = 'taj_core.catering.services.purchase_requirements.preview';
      const d = new frappe.ui.Dialog({title: __('Consolidated Purchase Requirements'), size: 'extra-large', fields: [
        {fieldname:'contexts', label:__('Service contexts'), fieldtype:'Table', reqd:1, in_place_edit:true, fields:[
          {fieldname:'menu', label:__('Menu'), fieldtype:'Link', options:'Catering Menu', reqd:1, in_list_view:1},
          {fieldname:'period', label:__('Period'), fieldtype:'Data', reqd:1, in_list_view:1},
          {fieldname:'meal', label:__('Meal'), fieldtype:'Data', reqd:1, in_list_view:1},
          {fieldname:'location', label:__('Location ID'), fieldtype:'Data', in_list_view:1},
          {fieldname:'persons', label:__('Persons'), fieldtype:'Int', reqd:1, in_list_view:1}]},
        {fieldname:'units', label:__('Alternative purchase UOM'), fieldtype:'Table', in_place_edit:true, fields:[
          {fieldname:'item_code', label:__('Item'), fieldtype:'Link', options:'Item', reqd:1, in_list_view:1},
          {fieldname:'uom', label:__('UOM'), fieldtype:'Link', options:'UOM', reqd:1, in_list_view:1}]},
        {fieldname:'result', fieldtype:'HTML'}],
        primary_action_label:__('Calculate'),
        async primary_action(v) {
          const out=d.fields_dict.result.$wrapper.empty();
          const units={};
          for(const r of v.units || []) { if(Object.prototype.hasOwnProperty.call(units,r.item_code)) { frappe.msgprint(__('Duplicate item UOM')); return; } units[r.item_code]=r.uom; }
          const r=await frappe.call({method,args:{contexts:JSON.stringify(v.contexts),purchase_units:JSON.stringify(units)},freeze:true});
          const data=r.message;
          $('<p>').text(data.status+' | '+data.rows.length+' items').appendTo(out);
          if(data.blockers.length) $('<pre>').text(JSON.stringify(data.blockers,null,2)).appendTo(out);
          const table=$('<table class="table table-bordered table-sm">').appendTo(out);
          const keys=['item_code','required_stock_qty','stock_uom','purchase_qty','purchase_uom','conversion_factor','surplus_stock_qty'];
          const head=$('<tr>').appendTo($('<thead>').appendTo(table));
          keys.forEach(k=>$('<th>').text(__(k)).appendTo(head));
          const body=$('<tbody>').appendTo(table);
          data.rows.forEach(row=>{const tr=$('<tr>').appendTo(body); keys.forEach(k=>$('<td>').text(row[k]).appendTo(tr));});
          $('<p>').text(__('Preview only. No Material Request created.')).appendTo(out);
          if (!data.blockers.length && data.rows.length) {
            const reviewed=JSON.stringify(data.rows);
            const contexts=JSON.stringify(v.contexts);
            const purchase_units=JSON.stringify(units);
            $('<button class="btn btn-primary">').text(__('Create Draft Material Request')).appendTo(out).on('click', () => {
              const confirmDialog=new frappe.ui.Dialog({title:__('Create Draft Material Request'),fields:[
                {fieldname:'company',fieldtype:'Link',options:'Company',label:__('Company'),reqd:1},
                {fieldname:'warehouse',fieldtype:'Link',options:'Warehouse',label:__('Warehouse'),reqd:1},
                {fieldname:'schedule_date',fieldtype:'Date',label:__('Required date'),reqd:1}
              ],primary_action_label:__('Create Draft'),async primary_action(values){
                const response=await frappe.call({method:'taj_core.catering.services.purchase_requirements.create_purchase_request',args:{...values,contexts,purchase_units,reviewed_rows:reviewed},freeze:true});
                confirmDialog.hide(); d.hide();
                frappe.set_route('Form','Material Request',response.message.name);
              }});
              confirmDialog.show();
            });
          }

        }});
      const groups=new Map();
      for(const r of frm.doc.dish_lines || []) {
        const key=JSON.stringify([r.service_period,r.meal_type]);
        if(!groups.has(key)) groups.set(key,new Set());
        groups.get(key).add(r.service_location || '');
      }
      const rows=[];
      for(const [key,locations] of groups) {
        const [period,meal]=JSON.parse(key);
        for(const location of locations) {
          if(!location && locations.size>1) continue;
          rows.push({menu:frm.doc.name,period,meal,location,persons:0});
        }
      }
      d.fields_dict.contexts.df.data=rows;
      d.fields_dict.contexts.grid.refresh();
      d.show();
    }, __('Actions'));
  }
});


frappe.ui.form.on("Catering Menu Dish Line", {
  async dish(frm, cdt, cdn) {
    // A replacement dish must not inherit the previous dish's exception.
    const dish = locals[cdt][cdn].dish;
    await frappe.model.set_value(cdt, cdn, "serving_qty", 0);
    if (!dish) return;
    const {message} = await frappe.db.get_value("Catering Dish", dish, ["serving_qty", "production_mode"]);
    const row = locals[cdt]?.[cdn];
    if (row?.dish === dish && !row.serving_qty && message?.production_mode !== "Batch Cook" && message?.serving_qty) {
      await frappe.model.set_value(cdt, cdn, "serving_qty", message.serving_qty);
    }
  }
});
