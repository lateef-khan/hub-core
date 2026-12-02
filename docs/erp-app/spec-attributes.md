# Spec attributes

A part has descriptive values, such as a size or a color, that make no variants. The ERP's Item `attributes`
table is the variant table: it is shown only for a template or a variant, and it is locked once stock exists.
So hub_erp adds its own tables and reuses the ERP's Item Attribute for the attributes and their values.
`apply_spec_attributes` makes them on every install and migrate of a site with the ERP; a second run changes
nothing. Item's `attributes` table is not touched.

- **Item** `spec_attributes` (Item Spec Attribute: `attribute`, a Link to Item Attribute, and
  `attribute_value`), at the end of the Details tab, after the description.
- **Item Group** `spec_attributes` (Item Group Spec Attribute: `attribute`): the attributes the Items of the
  group, and of its sub-groups, are expected to have. It is a setting. Nothing is listed until a user lists it.

On every Item save (`validate`):

1. The Item gets an empty row for each attribute listed on its Item Group or on a group above it that the Item
   has no row for. A row is never removed: a row a user typed, and a row left by a move to another group, stay.
2. Each row with a value is checked with the ERP's own checks for a variant (`item_variant.py`): a numeric
   Item Attribute needs a number inside its range and increment (`validate_is_incremental`); any other needs a
   value of its list (`validate_item_attribute_value`). A numeric value that is not a number is refused, and a
   number is saved in one form (`4.0` and `04` are saved as `4`), so the report finds equal numbers. A row with
   no value passes, and so does any listed value when Item Variant Settings allows renaming attribute values.
   These checks do not look at stock, so an Item with stock can still change its values.

The Query Report **Same Spec Items** (module Hub ERP, in `hub_erp/report/`) takes an Item and lists the other
enabled Items of the same Item Group that have the same attribute values: the same set of attributes with a
value, and the same value for each. A row with no value counts as not set. It is the finder for parts that
may be merged. An Item with no value in any row has no match.
