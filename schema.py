import os, json, django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "settings")
django.setup()
from registry.services import actions, f

security = {
    "session": {"type": "apiKey", "in": "cookie", "name": "sessionid"},
    "csrf": {"type": "apiKey", "in": "header", "name": "X-CSRFToken"},
}
schema = dict(
    openapi="3.0.3",
    info=dict(
        title="EAF portal commands",
        version="1.0.0",
        description="Log in using the same host portal and submit the current CSRF token. Staff require a recent MFA session. All IDs are strings.",
    ),
    components=dict(securitySchemes=security),
    security=[dict(session=[], csrf=[])],
    paths={},
)
for name, (perm, label, fields) in actions.items():
    props = {}
    for k, v in fields.items():
        p = dict(type="string")
        if isinstance(v, f.FileField):
            p.update(format="binary")
        elif isinstance(v, f.BooleanField):
            p.update(type="boolean")
        elif isinstance(v, f.DateField):
            p.update(format="date")
        elif isinstance(v, f.MultipleChoiceField):
            p = dict(type="array", items=dict(type="string"))
        elif isinstance(v, f.ChoiceField) and not isinstance(v, f.ModelChoiceField):
            p.update(enum=[x for x, y in v.choices])
        if name == "renew" and k == "athlete":
            p.update(
                format="uuid",
                description="Required for clubs. Free accounts resolve their own athlete.",
            )
        props[k] = p
    if name == "payment":
        props["reference"][
            "description"
        ] = "Exact original bank reference, including leading zeros."
        props["confirm"] = dict(
            type="boolean",
            description="Required true for a group after reviewing all fees and the total.",
        )
        props["confirmed_items"] = dict(
            type="array",
            items=dict(type="string"),
            description="Repeat once per application ID in the confirmed group.",
        )
    body = dict(
        type="object",
        properties=props,
        required=[
            k
            for k, v in fields.items()
            if v.required and not (name == "new" and k in ("birth", "gender"))
        ],
    )
    key = next(
        (
            target
            for target, names in [
                ("0", "new renew multi claim"),
                ("batch UUID", "submit refresh payment ship"),
                ("document", "upload document"),
                ("payment", "verify reject receipt"),
                ("policy", "template"),
                ("user", "authorize"),
                ("athlete UUID", "transfer profile"),
                ("claim", "link"),
                ("transfer", "decide"),
            ]
            if name in names.split()
        ),
        "item",
    )
    schema["paths"]["/api/v1/" + name + "/{key}/"] = {
        "post": dict(
            operationId=name,
            summary=label,
            description="Permission " + (perm or "applicant") + " · key = " + key,
            parameters=[
                dict(
                    name="key",
                    required=True,
                    **{"in": "path"},
                    schema=dict(type="string")
                )
            ],
            requestBody=dict(
                required=True, content={"multipart/form-data": dict(schema=body)}
            ),
            responses={
                "200": dict(
                    description="Committed",
                    content={
                        "application/json": dict(
                            schema=dict(
                                type="object", properties={"id": dict(type="string")}
                            )
                        )
                    },
                ),
                "400": dict(description="Validation failure or conflict"),
                "403": dict(description="Denied"),
            },
        )
    }
with open("openapi.json", "w", encoding="utf8") as file:
    json.dump(schema, file, ensure_ascii=False, indent=2)
