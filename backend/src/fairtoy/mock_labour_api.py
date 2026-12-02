from fastapi import FastAPI, HTTPException, Query

app = FastAPI(title="FairToy Mock Labour API")


# These records are synthetic examples for local development.
MOCK_FACTORIES = {
    "224 industrial park rd, bien hoa, vietnam":  {
        "address": "224 Industrial Park Rd, Bien Hoa, Vietnam",
        "polygon": {
            "type": "Polygon",
            "coordinates": [[
                [106.82, 10.95],
                [106.83, 10.95],
                [106.83, 10.96],
                [106.82, 10.96],
                [106.82, 10.95],
            ]],
        },
        "prevalence_per_1000": 12.4,
        "last_refreshed": "2026-01-15",
    },
    "304 industrial estate rd, rayong, thailand": {
        "address": "304 Industrial Estate Rd, Rayong, Thailand",
        "polygon": {
            "type": "Polygon",
            "coordinates": [[
                [101.28, 12.68],
                [101.29, 12.68],
                [101.29, 12.69],
                [101.28, 12.69],
                [101.28, 12.68],
            ]],
        },
        "prevalence_per_1000": 8.7,
        "last_refreshed": "2026-01-15",
    },
    "51 lorong kilang, penang, malaysia": {
        "address": "51 Lorong Kilang, Penang, Malaysia",
        "polygon": {
            "type": "Polygon",
            "coordinates": [[
                [100.33, 5.41],
                [100.34, 5.41],
                [100.34, 5.42],
                [100.33, 5.42],
                [100.33, 5.41],
            ]],
        },
        "prevalence_per_1000": 5.2,
        "last_refreshed": "2026-01-15",
    },
        "351 cavite economic zone, cavite, philippines": {
        "address": "351 Cavite Economic Zone, Cavite, Philippines",
        "polygon": {
            "type": "Polygon",
            "coordinates": [[
                [120.88, 14.28],
                [120.89, 14.28],
                [120.89, 14.29],
                [120.88, 14.29],
                [120.88, 14.28],
            ]],
        },
        "prevalence_per_1000": 14.6,
        "last_refreshed": "2026-11-02",
    },

    "273 jalan perindustrian, bekasi, indonesia": {
        "address": "273 Jalan Perindustrian, Bekasi, Indonesia",
        "polygon": {
            "type": "Polygon",
            "coordinates": [[
                [107.00, -6.25],
                [107.01, -6.25],
                [107.01, -6.24],
                [107.00, -6.24],
                [107.00, -6.25],
            ]],
        },
        "prevalence_per_1000": 9.3,
        "last_refreshed": "2026-11-02",
    },
}


@app.get("/lookup")
def lookup_factory(address: str = Query(..., min_length=1)):
    """Return synthetic labour-risk data for a matching factory address."""

    key = " ".join(address.lower().split())

    factory = MOCK_FACTORIES.get(key)

    if factory is None:
        raise HTTPException(
            status_code=404,
            detail="No matching factory address found",
        )

    return {
        **factory,
        "source": "synthetic_mock_data",
    }