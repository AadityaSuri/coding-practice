def step_report(readings: list[str], goals: list[str], queries: list[str]) -> list[int]:
    """Return one integer answer per query, in order. See level1.md."""

    user_data = {}

    for reading in readings:
        user_id, day, steps = reading.split(",")
        day, steps = int(day), int(steps)

        if user_id not in user_data:
            user_data[user_id] = {
                "total": steps,
                "dailysteps": [0] * 3650,
                "best": [day, steps]
            }
            user_data[user_id]["dailysteps"][day] = steps

        else:
            user_data[user_id]["total"] += steps
            user_data[user_id]["dailysteps"][day] = steps
            maxday, maxcurrsteps = user_data[user_id]["best"]
            if steps > maxcurrsteps:
                user_data[user_id]["best"] = [day, steps]
            if steps == maxcurrsteps:
                if day < maxday:
                    user_data[user_id]["best"] = [day, steps]

    # print(user_data)

    ret = []

    for query in queries:
        querysplit = query.split("")
        op = querysplit[0]
        user_id = querysplit[1]

        match op:
            case "TOTAL":
                ret.append(user_data[user_id]["total"])
            case "DAY":
                day = int(querysplit[2])
                ret.append(user_data[user_id]["dailysteps"][day])
            case "BEST":
                ret.append(user_data[user_id][0])

    return ret


    