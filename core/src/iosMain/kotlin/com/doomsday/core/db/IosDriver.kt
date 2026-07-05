package com.doomsday.core.db

import app.cash.sqldelight.db.SqlDriver
import app.cash.sqldelight.driver.native.NativeSqliteDriver
import co.touchlab.sqliter.DatabaseConfiguration

/**
 * iOS driver over the bundled doom.db. `create = {}` means the schema is never (re)created —
 * the file is the packed dataset, read at its shipped [path]. Read-only enforcement at the
 * SQLite-open level is finalized with the app's bundle-copy path in G5 (apps/ios).
 */
actual fun openReadOnlyDriver(path: String): SqlDriver =
    NativeSqliteDriver(
        DatabaseConfiguration(
            name = path.substringAfterLast('/'),
            version = 1,
            create = {},
            extendedConfig = DatabaseConfiguration.Extended(basePath = path.substringBeforeLast('/')),
        ),
    )
