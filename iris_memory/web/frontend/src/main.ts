import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createVuetify } from 'vuetify'
import 'vuetify/styles'
import './styles/iris-common.css'

import { MdiSvgIcon } from './MdiSvgIcon'
import App from './App.vue'
import router from './router'

/**
 * Material Design 3 主题
 *
 * 色值来自 Ui-taste 规范库（knowledge/design-tokens.json），
 * 该库已通过 verify_m3.py 与官方 spec 逐项核验：
 * material-web v0_192 + androidx M3E v0_210，39 项一致 / 0 差异。
 *
 * 角色遵循 M3 配对规则（primary/on-primary 等成对使用），
 * 品牌主色沿用项目原有的紫色 #7C4DFF 生成的 tonal palette，
 * 不引入十六进制字面量到组件中。
 */
const vuetify = createVuetify({
  icons: {
    defaultSet: 'mdi',
    sets: {
      mdi: {
        component: MdiSvgIcon as any
      }
    }
  },
  theme: {
    defaultTheme: 'dark',
    themes: {
      light: {
        colors: {
          primary: "#6920ff",
          // M3 已废弃 background/on-background，Vuetify 的 .v-application 仍在用；
          // 映射到 surface/onSurface 保持语义正确
          background: "#FAF9FF",
          onBackground: "#18181D",
          onPrimary: "#FFFFFF",
          primaryContainer: "#e8deff",
          onPrimaryContainer: "#20005f",
          secondary: "#5E5E68",
          onSecondary: "#FFFFFF",
          secondaryContainer: "#E3E1EC",
          onSecondaryContainer: "#1A1B21",
          tertiary: "#386662",
          onTertiary: "#FFFFFF",
          tertiaryContainer: "#BCEEE8",
          onTertiaryContainer: "#00201E",
          error: "#BA1A1A",
          onError: "#FFFFFF",
          errorContainer: "#FFDAD6",
          onErrorContainer: "#410002",
          success: "#1C6C33",
          onSuccess: "#FFFFFF",
          successContainer: "#A1F4B2",
          onSuccessContainer: "#00210B",
          warning: "#785900",
          onWarning: "#FFFFFF",
          warningContainer: "#FFDF9E",
          onWarningContainer: "#251A00",
          info: "#2C619B",
          onInfo: "#FFFFFF",
          infoContainer: "#D3E3FF",
          onInfoContainer: "#001D36",
          surface: "#FAF9FF",
          surfaceDim: "#DDDCE4",
          surfaceBright: "#FAF9FF",
          surfaceContainerLowest: "#FFFFFF",
          surfaceContainerLow: "#F4F3FA",
          surfaceContainer: "#EFEEF5",
          surfaceContainerHigh: "#EAE9F0",
          surfaceContainerHighest: "#E4E3EB",
          onSurface: "#18181D",
          onSurfaceVariant: "#45464F",
          outline: "#767680",
          outlineVariant: "#C6C5D0",
          inverseSurface: "#E4E3EB",
          inverseOnSurface: "#2F2F36",
          inversePrimary: "#cdbdff",
          shadow: "#000000",
          scrim: "#000000",
          focusRing: "#6920ff",
        },
      },
      dark: {
        colors: {
          primary: "#cdbdff",
          background: "#0F0F14",
          onBackground: "#E4E3EB",
          onPrimary: "#370096",
          primaryContainer: "#4f00d0",
          onPrimaryContainer: "#e8deff",
          secondary: "#C7C5D0",
          onSecondary: "#2F3038",
          secondaryContainer: "#464650",
          onSecondaryContainer: "#E3E1EC",
          tertiary: "#A1D2CC",
          onTertiary: "#003734",
          tertiaryContainer: "#1D4E4A",
          onTertiaryContainer: "#BCEEE8",
          error: "#FFB4AB",
          onError: "#690005",
          errorContainer: "#93000A",
          onErrorContainer: "#FFDAD6",
          success: "#86D798",
          onSuccess: "#003916",
          successContainer: "#005322",
          onSuccessContainer: "#A1F4B2",
          warning: "#F5BF48",
          onWarning: "#3F2E00",
          warningContainer: "#5B4300",
          onWarningContainer: "#FFDF9E",
          info: "#A7C8FF",
          onInfo: "#003257",
          infoContainer: "#00497B",
          onInfoContainer: "#D3E3FF",
          surface: "#0F0F14",
          surfaceDim: "#0F0F14",
          surfaceBright: "#38383F",
          surfaceContainerLowest: "#0B0B0F",
          surfaceContainerLow: "#18181D",
          surfaceContainer: "#1C1C22",
          surfaceContainerHigh: "#26262D",
          surfaceContainerHighest: "#34343B",
          onSurface: "#E4E3EB",
          onSurfaceVariant: "#C6C5D0",
          outline: "#8F909A",
          outlineVariant: "#45464F",
          inverseSurface: "#2F2F36",
          inverseOnSurface: "#F2F1F8",
          inversePrimary: "#6920ff",
          shadow: "#000000",
          scrim: "#000000",
          focusRing: "#cdbdff",
        },
      },
    }
  }
})

const pinia = createPinia()
const app = createApp(App)

app.use(pinia)
app.use(router)
app.use(vuetify)

app.mount('#app')