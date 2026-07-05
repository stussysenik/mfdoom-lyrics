package com.doomsday.core.db

import app.cash.sqldelight.db.SqlDriver
import app.cash.sqldelight.driver.jdbc.sqlite.JdbcSqliteDriver

/**
 * JVM driver used by tests and the jvm target. `mode=ro&immutable=1` opens the file strictly
 * read-only — the dataset is never mutated at runtime (INV-4).
 */
actual fun openReadOnlyDriver(path: String): SqlDriver =
    JdbcSqliteDriver("jdbc:sqlite:file:$path?mode=ro&immutable=1")
