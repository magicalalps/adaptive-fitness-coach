import { ActivityIndicator, View } from "react-native";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";

import { useAuth } from "../context/AuthContext";
import LoginScreen from "../screens/LoginScreen";
import RegisterScreen from "../screens/RegisterScreen";
import GoalSetupScreen from "../screens/GoalSetupScreen";
import HomeScreen from "../screens/HomeScreen";
import ConnectWearableScreen from "../screens/ConnectWearableScreen";
import SyncedDataScreen from "../screens/SyncedDataScreen";
import MetricReadingsScreen from "../screens/MetricReadingsScreen";
import BaselinesScreen from "../screens/BaselinesScreen";
import TrendsScreen from "../screens/TrendsScreen";
import WorkoutsScreen from "../screens/WorkoutsScreen";
import RunningScreen from "../screens/RunningScreen";
import type { MetricType, SourcePlatform } from "../types/ingestion";

export type AuthStackParamList = {
  Login: undefined;
  Register: undefined;
};

export type MainStackParamList = {
  Home: undefined;
  GoalSetup: undefined;
  ConnectWearable: undefined;
  SyncedData: { source: SourcePlatform };
  MetricReadings: { source: SourcePlatform; metric: MetricType };
  Baselines: undefined;
  Trends: undefined;
  Workouts: undefined;
  Running: undefined;
};

const AuthStack = createNativeStackNavigator<AuthStackParamList>();
const MainStack = createNativeStackNavigator<MainStackParamList>();

function AuthNavigator() {
  return (
    <AuthStack.Navigator screenOptions={{ headerShown: false }}>
      <AuthStack.Screen name="Login" component={LoginScreen} />
      <AuthStack.Screen name="Register" component={RegisterScreen} />
    </AuthStack.Navigator>
  );
}

function MainNavigator() {
  return (
    <MainStack.Navigator>
      <MainStack.Screen name="Home" component={HomeScreen} options={{ headerShown: false }} />
      <MainStack.Screen
        name="GoalSetup"
        component={GoalSetupScreen}
        options={{ title: "Set a goal" }}
      />
      <MainStack.Screen
        name="ConnectWearable"
        component={ConnectWearableScreen}
        options={{ title: "Connect a wearable" }}
      />
      <MainStack.Screen
        name="SyncedData"
        component={SyncedDataScreen}
        options={{ title: "Synced from Apple Health" }}
      />
      <MainStack.Screen name="MetricReadings" component={MetricReadingsScreen} />
      <MainStack.Screen name="Baselines" component={BaselinesScreen} options={{ title: "Your baselines" }} />
      <MainStack.Screen name="Trends" component={TrendsScreen} options={{ title: "Your trends" }} />
      <MainStack.Screen name="Workouts" component={WorkoutsScreen} options={{ title: "Your workouts" }} />
      <MainStack.Screen name="Running" component={RunningScreen} options={{ title: "Your running" }} />
    </MainStack.Navigator>
  );
}

export default function RootNavigator() {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) {
    return (
      <View style={{ flex: 1, justifyContent: "center", alignItems: "center" }}>
        <ActivityIndicator />
      </View>
    );
  }

  return (
    <NavigationContainer>{isAuthenticated ? <MainNavigator /> : <AuthNavigator />}</NavigationContainer>
  );
}
